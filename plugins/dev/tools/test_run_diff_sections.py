"""Tests for run_diff_sections.py: the commits a phase made outside its Target and those of the
run's own rounds, in the diff files, as the doc phase's show them.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_diff_sections.py` or via pytest.
"""

import copy
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import kc_session  # noqa: E402
import loop_git  # noqa: E402
from testkit_diffs import (  # noqa: E402
    LEDGER_SUMMARY,
    OWN,
    SECRET_PATH,
    SHA_D,
    assert_no_secret_on_disk,
    one_line_diff,
    own_commits,
    secret_change,
)
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, SpawningLoop, V, run_to_exit  # noqa: E402
from testkit_script import fixer_commits  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    doc_phase_resume,
    flat,
    green_sweep,
    landed_in,
    load_state,
    make_slice,
    merged_state,
    reported,
    sibling_phase_slice,
    with_state,
)
from testkit_verdicts import SHA_A, SHA_B, SHA_B2, SHA_C, bump_row, ledger  # noqa: E402

# -- a phase's commits outside its Target in the doc diff (AIWF-67) -----------
#
# Ansible slice 057's P6 and P7 each corrected a runbook in /work/Ansible, the
# repo P3 landed in, and listed the commit in their `Review:` ledgers beside
# commits in /work/scratch/TerraformState, which no phase targets. Ansible's
# doc diff carried P3's section alone: the corrections were on the doc branch
# and went undocumented.

def test_a_ledgers_commits_join_the_doc_diff_after_the_landed_sections():
    """Slice 057's shape: P1 lands in the repo, and so does P2, whose ledger
    gained a commit there, one in a clone no phase targets, the first again
    under a path inside the repo, and one P1's range already carries. A
    pair the ledger held when P2 began is not P2's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Roles", PROJECT, True),
            ("2", "Runbook", PROJECT, True, "Review: ledger.md\n")])
        tf = Path(tmp) / "scratch" / "TerraformState"
        tf.mkdir(parents=True)
        roles = repo / "roles"
        roles.mkdir()
        (slice_dir / "ledger.md").write_text(ledger(
            ("Old", "/work/scratch/Old", SHA_B2),
            ("Ansible", str(repo), SHA_A),
            ("TerraformState", str(tf), SHA_B),
            ("Ansible", str(roles), SHA_A),
            ("Ansible", str(repo), SHA_C)))
        doc_phase_resume(slice_dir, repo, {
            "1": landed_in(repo, "base123", "abc123"),
            "2": {**landed_in(repo, "abc123", "def456"),
                  "review_set_start": [["/work/scratch/Old", SHA_B2]],
                  "review_set_ambiguous_start": []}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo), str(roles): str(repo),
                       str(tf): str(tf)}
        g.parents = {SHA_A: "a1" * 20, SHA_B: "b1" * 20, SHA_C: "c1" * 20}
        # P1's range carries SHA_C: its head reaches it, its base does not
        g.merged.add(SHA_C)
        g.not_in.add((SHA_C, "base123"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diffs = [one_line_diff(name)
                   for name in ("p1.py", "p2.py", "runbook.md", "main.tf")]
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert sorted(f.name for f in out_dir.glob("*.diff")) == [
            "TerraformState.diff", "repo.diff"]
        text = (out_dir / "repo.diff").read_text()
        assert [line for line in text.splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1: git diff base123..abc123",
            f"{repo} — P2: git diff abc123..def456",
            f"{repo} — P2, ledger ledger.md: git diff a1a1a1a1a1a1.."
            f"{SHA_A[:12]}"]
        assert text.endswith(f"{SHA_A[:12]}\n\n{g.stat}\n\n"
                             + one_line_diff("runbook.md") + "\n")
        assert (out_dir / "TerraformState.diff").read_text() == (
            f"{tf} — P2, ledger ledger.md: git diff b1b1b1b1b1b1.."
            f"{SHA_B[:12]}\n\n{g.stat}\n\n" + one_line_diff("main.tf") + "\n")
        # the pair from before P2 and the commit P1's range carries are
        # diffed nowhere
        assert not [c for _, c in g.calls if c[0] == "diff" and any(
            SHA_B2 in a or SHA_C in a for a in c)]
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {out_dir / 'repo.diff'} (P1: {LEDGER_SUMMARY}; "
                f"P2: {LEDGER_SUMMARY}; P2 ledger {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY})\n"
                f"- {tf}: {out_dir / 'TerraformState.diff'} (P2 ledger "
                f"{SHA_B[:12]}: {LEDGER_SUMMARY}) — no phase's Target: "
                "nothing pushes a doc edit there, so a doc this needs goes in "
                "the close-out report\n- The plan is") in prompt
        assert "/work/scratch/Old" not in prompt


def test_ledger_lines_the_driver_cannot_diff_are_named_and_in_no_file():
    """A gained line naming a path that is no checkout (missing, or a plain
    directory), a commit its clone does not have, a root commit, or more
    than one commit is a row of its own after the phases' rows — P2 merged
    with no range on record, and its ledger is read all the same. A line
    naming two commits the ledger held when P2 began is not P2's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Roles", PROJECT, True),
            ("2", "Runbook", PROJECT, True, "Review: ledger.md\n")])
        gone, plain = Path(tmp) / "gone", Path(tmp) / "plain"
        plain.mkdir()
        (slice_dir / "ledger.md").write_text(
            ledger(("Gone", str(gone), SHA_A), ("Plain", str(plain), SHA_A),
                   ("Ansible", str(repo), SHA_B),
                   ("Ansible", str(repo), SHA_C))
            + bump_row(str(repo), SHA_B2, SHA_A)
            + bump_row("/work/scratch/Old", SHA_B, SHA_B2))
        doc_phase_resume(slice_dir, repo, {
            "1": landed_in(repo, "base123", "abc123"),
            "2": {"review_set_start": [], "review_set_ambiguous_start": [
                ["/work/scratch/Old", [SHA_B, SHA_B2]]]}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo), str(plain): ""}
        g.parents = {SHA_A: "a1" * 20}   # SHA_C has none: a root commit
        g.fails.add(("rev-parse", "--verify", "--quiet", f"{SHA_B}^{{commit}}"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        tail = "so its changes are not in the files above"
        assert (f"- {repo}: {slice_dir / 'doc_phase' / 'repo.diff'} (P1: "
                f"{LEDGER_SUMMARY})\n"
                "- P2: merged with no range on record (an earlier plugin "
                "version, a resume past a crash at its merge, or its commits "
                "rewritten by hand) — its changes are not in the files "
                "above\n"
                f"- P2: {gone} {SHA_A} in ledger.md — not a git checkout, "
                f"{tail}\n"
                f"- P2: {plain} {SHA_A} in ledger.md — not a git checkout, "
                f"{tail}\n"
                f"- P2: {repo} {SHA_B} in ledger.md — no such commit there, "
                f"{tail}\n"
                f"- P2: {repo} {SHA_C} in ledger.md — a root commit, with no "
                f"parent to diff against, {tail}\n"
                f"- P2: ledger.md names more than one commit for {repo} on one "
                f"line ({SHA_B2}, {SHA_A}) — the driver cannot tell which is "
                "the phase's, so none of them is in the files above\n"
                "- The plan is") in prompt
        assert "/work/scratch/Old" not in prompt
        assert [f.name for f in (slice_dir / "doc_phase").glob("*.diff")] == [
            "repo.diff"]
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert text.count(f"{repo} — ") == 1
        assert not [c for _, c in g.calls if c[0] == "diff" and any(
            sha in a for a in c for sha in (SHA_A, SHA_B, SHA_C, SHA_B2))]
        log = (slice_dir / "log.txt").read_text()
        assert (f"doc phase: P2 ledger ledger.md: {gone} {SHA_A} — not a git "
                "checkout; its changes are not in the diff files\n") in log
        assert (f"doc phase: P2 ledger ledger.md: {repo} {SHA_C} — a root "
                "commit, with no parent to diff against; its changes are not "
                "in the diff files\n") in log
        assert (f"doc phase: P2 ledger ledger.md names more than one commit "
                f"for {repo} on one line ({SHA_B2}, {SHA_A}); none of them is "
                "in the diff files\n") in log


def test_a_ledger_section_is_redacted_over_its_commit_and_parent():
    """The redactor reads a ledger section's blobs at the commit's parent and
    at the commit itself. P1's own range came out empty, and the repo still
    gets a file for its ledger commit, and no `no changes` row."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Rotate", PROJECT, True, "Review: ledger.md\n")])
        (slice_dir / "ledger.md").write_text(
            ledger(("Ansible", str(repo), SHA_A)))
        doc_phase_resume(slice_dir, repo, {
            "1": {**landed_in(repo, "base123", "abc123"),
                  "review_set_start": [], "review_set_ambiguous_start": []}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        parent = "a1" * 20
        g.toplevels = {str(repo): str(repo)}
        g.parents = {SHA_A: parent}
        diff, old, new = secret_change("S3CRETKEYVALUE", "N3WKEYVALUE00")
        g.stats = {"base123..abc123": ""}
        g.stat = f" {SECRET_PATH} | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = diff
        g.blobs = {(parent, SECRET_PATH): old, (SHA_A, SECRET_PATH): new}
        assert run_to_exit(r) == 0
        path = slice_dir / "doc_phase" / "repo.diff"
        text = path.read_text()
        assert text.startswith(
            f"{repo} — P1, ledger ledger.md: git diff {parent[:12]}.."
            f"{SHA_A[:12]}\n\n {SECRET_PATH} | 2 +-\n")
        assert text.splitlines()[-3:] == [
            "-[Secret ca-key: 1 data line]", "+[Secret ca-key: 1 data line]",
            " [Secret ca-key: 1 data line]"]
        shows = [c for _, c in g.calls if c[0] == "show"]
        assert ("show", f"{parent}:{SECRET_PATH}") in shows
        assert ("show", f"{SHA_A}:{SECRET_PATH}") in shows
        assert_no_secret_on_disk(slice_dir)
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1 ledger {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY})\n- The plan is") in prompt
        assert f"- {repo}: no changes" not in prompt
        assert (f"doc phase: 3 Secret data line(s) stubbed in {path}"
                in (slice_dir / "log.txt").read_text())


# -- the slice's own commits after its phases in the doc diff (AIWF-260/285) --
#
# PilotApp slice 066: a session at the tail committed a schema, docstring and
# OpenAPI reword straight on main. No phase's range and no ledger carried it,
# so the doc diff had no section for it and the doc-writer found it by
# `git log` (AIWF-260). The section that closes each file now credits a
# commit by the sha its maker reported, never by a range over the base
# (AIWF-285): in slice 072 other Pilot sessions committed to the shared spec
# tree inside the ranges of the run's own rounds, and in slice 069 the test
# round's rebase rewrote main under its own range.

SHA_OTHER = "0e" * 20


def test_only_the_commits_each_round_reported_are_credited_on_a_shared_base():
    """Slice 072's shape: another session commits on main while the full
    run's test-fixer works, and again while the acceptance round does. The
    fixer reports its commit in the repo, the acceptance round one there and
    one in the spec repo, and those are all the closing sections hold, the
    fixer's in the doc phase's first run and the acceptance round's in the one
    that follows its phase: what the other session put on main is in no
    section, and no range over the base is read for it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = str(loop_git.spec_root_for(slice_dir))

        def another_session(head):
            def effect(loop):
                loop.fake_git.head = head
                loop.sweep_reds.clear()
            return effect

        def appends(loop):
            another_session(SHA_C)(loop)
            append_phase("2", "The gap")(loop)

        tested = [*reported(specs, SHA_B2), *reported(repo, SHA_B)]
        script = [V["exec_done"],
                  ("test-fixer", {"outcome": "clean", "summary": "reworded",
                                  "commits": reported(repo, SHA_A)},
                   another_session(SHA_OTHER)), V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "a gap",
                                  "commits": tested}, appends),
                  V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo,
                         sweep_reds={(PROJECT, "test")})
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_B2)}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("x.py")
        assert run_to_exit(r) == 0 and not r.script
        assert [(rec["role"], rec["round"], rec.get("commits"))
                for rec in load_state(slice_dir)["base_dispatches"]] == [
            ("test-fixer", 1, reported(repo, SHA_A)),
            ("test-agent", 1, tested), ("test-agent", 2, None)]
        first, second = slice_dir / "doc_phase", slice_dir / "doc_phase/r2"
        for out_dir, own in (
                (first, (SHA_A, "the test-fixer on a full test run's red (r1)")),
                (second, (SHA_B, "the test agent (acceptance r1)"))):
            text = (out_dir / "repo.diff").read_text()
            assert [line for line in text.splitlines()
                    if line.startswith(f"{repo} — ")][1:] == [
                f"{repo} — {OWN}"]
            assert text.endswith(own_commits(repo, (*own, g.stat, g.diff)))
            assert text.count(", made by ") == 1
        assert not (first / "specs.diff").exists()
        assert (second / "specs.diff").read_text() == own_commits(
            specs, (SHA_B2, "the test agent (acceptance r1)", g.stat, g.diff))
        # the other session's commits are in no file, and no range over the
        # base was listed
        for path in first.rglob("*.diff"):
            for sha in (SHA_OTHER, SHA_C):
                assert f"commit {sha[:12]}" not in path.read_text()
        assert not [c for _, c in g.calls if c[0] == "rev-list"
                    and "--first-parent" in c]
        prompts = [p for role, p in r.prompts if role == "doc-writer"]
        assert (f"- {repo}: {first / 'repo.diff'} (P1: {LEDGER_SUMMARY}; "
                f"test-fixer r1 {SHA_A[:12]}: {LEDGER_SUMMARY})\n"
                "- The plan is") in prompts[0]
        assert (f"- {repo}: {second / 'repo.diff'} (P2: {LEDGER_SUMMARY}; "
                f"acceptance r1 {SHA_B[:12]}: {LEDGER_SUMMARY})\n"
                f"- {specs}: {second / 'specs.diff'} (acceptance r1 "
                f"{SHA_B2[:12]}: {LEDGER_SUMMARY})\n- The plan is") \
            in prompts[1]
        assert ("this run is for P2, merged since. The files below carry that "
                "work, and the slice's own commits since the docs were last "
                "written.") in flat(prompts[1])


def test_the_sweep_fixers_commits_are_the_doc_diffs_and_none_taken_back():
    """In dispatch order, before the acceptance round that followed it, by the
    sha it reported; one the driver took back is credited nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "One", PROJECT, True)])
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir, base_dispatches=[
            {"role": "test-fixer", "round": 1, "sweep": 1, "as": "clean",
             "repo": str(repo), "component": PROJECT,
             "commits": reported(repo, SHA_A)},
            {"role": "test-fixer", "round": 2, "sweep": 2, "as": "issues",
             "repo": str(repo), "component": "other", "commits": []},
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_B)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True,
                         repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B)}
        stat = g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diffs = [one_line_diff(n) for n in ("p1.py", "fix.py", "c.py")]
        assert run_to_exit(r) == 0
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert text.endswith(own_commits(
            repo,
            (SHA_A, "the test-fixer on a full test run's red (r1)", stat,
             one_line_diff("fix.py")),
            (SHA_B, "the test agent (acceptance r1)", stat,
             one_line_diff("c.py"))))
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"; test-fixer r1 {SHA_A[:12]}: {LEDGER_SUMMARY}; " in prompt
        assert "test-fixer r2" not in prompt


def test_a_rebase_and_its_fixes_the_test_round_reported_close_the_file():
    """Slice 069's shape: the test round rebased main onto origin,
    rewriting the phases' and the test-fixer's commits, then committed
    the renumbering of the slice's migrations and two test fixes, and the
    round reported all three. They close the file after P1 — and so does
    the fixer's commit from before the rebase, which main no longer
    carries: a reported commit is held to no branch's history."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "Migrations", PROJECT,
                                                   True)])
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir, base_dispatches=[
            {"role": "test-fixer", "round": 1,
             "commits": reported(repo, SHA_A)},
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_B, SHA_C, SHA_B2)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.head = "rebased1"   # main as the rebase left it, carrying none
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_C,
                                                   SHA_B2)}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        names = ("p1.py", "fixer.py", "renumber.py", "fix1.py", "fix2.py")
        g.diffs = [one_line_diff(name) for name in names]
        assert run_to_exit(r) == 0
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert [line for line in text.splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1: git diff base123..abc123", f"{repo} — {OWN}"]
        tested = "the test agent (acceptance r1)"
        assert text.endswith(own_commits(
            repo,
            (SHA_A, "the test-fixer on a full test run's red (r1)", g.stat,
             one_line_diff("fixer.py")),
            (SHA_B, tested, g.stat, one_line_diff("renumber.py")),
            (SHA_C, tested, g.stat, one_line_diff("fix1.py")),
            (SHA_B2, tested, g.stat, one_line_diff("fix2.py"))))
        log = (slice_dir / "log.txt").read_text()
        assert "rewritten" not in log and "not in the diff files" not in log


def test_the_slices_own_commits_are_one_section_closing_the_file():
    """After P1's landing and its ledger commit, one section closes the
    file: a block per reported commit in dispatch order, the full runs'
    test-fixers and the acceptance rounds as they came, and the dispatch row a
    summary per commit. A round that left no commit adds nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Schema", PROJECT, True, "Review: ledger.md\n")])
        (slice_dir / "ledger.md").write_text(
            ledger(("App", str(repo), SHA_D)))
        doc_phase_resume(slice_dir, repo, {
            "1": {**landed_in(repo, "base123", "abc123"),
                  "review_set_start": [], "review_set_ambiguous_start": []}})
        with_state(slice_dir, base_dispatches=[
            {"role": role, "round": n, "commits": reported(repo, *shas)}
            for role, n, shas in (
                ("test-fixer", 1, (SHA_A,)), ("test-fixer", 2, ()),
                ("test-agent", 1, (SHA_B,)), ("test-fixer", 3, (SHA_B2,)),
                ("test-agent", 2, (SHA_C,)))])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_B2,
                                                   SHA_C, SHA_D)}
        stat = g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        names = ("p1.py", "ledger.py", "fixer.py", "tested.py", "again.py",
                 "late.py")
        g.diffs = [one_line_diff(name) for name in names]
        assert run_to_exit(r) == 0
        path = slice_dir / "doc_phase" / "repo.diff"
        assert path.read_text() == "\n".join([
            f"{repo} — P1: git diff base123..abc123\n\n{stat}\n\n"
            + one_line_diff("p1.py") + "\n",
            f"{repo} — P1, ledger ledger.md: git diff {'d4' * 6}.."
            f"{SHA_D[:12]}\n\n{stat}\n\n" + one_line_diff("ledger.py") + "\n",
            own_commits(
                repo,
                (SHA_A, "the test-fixer on a full test run's red (r1)", stat,
                 one_line_diff("fixer.py")),
                (SHA_B, "the test agent (acceptance r1)", stat,
                 one_line_diff("tested.py")),
                (SHA_B2, "the test-fixer on a full test run's red (r3)", stat,
                 one_line_diff("again.py")),
                (SHA_C, "the test agent (acceptance r2)", stat,
                 one_line_diff("late.py")))])
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1: {LEDGER_SUMMARY}; P1 ledger "
                f"{SHA_D[:12]}: {LEDGER_SUMMARY}; test-fixer r1 {SHA_A[:12]}: "
                f"{LEDGER_SUMMARY}; acceptance r1 {SHA_B[:12]}: "
                f"{LEDGER_SUMMARY}; test-fixer r3 {SHA_B2[:12]}: "
                f"{LEDGER_SUMMARY}; acceptance r2 {SHA_C[:12]}: "
                f"{LEDGER_SUMMARY})\n- The plan is") in prompt
        assert ("and, closing the file, a section for the slice's own commits "
                "after its phases: each commit the full test run's test-fixer, "
                "the wrap-up or a test-agent round made") in flat(prompt)


def test_a_reported_commit_a_phase_or_the_ledger_carries_is_not_repeated():
    """A reported commit P1's range carries, one the ledger lists, and one
    an earlier entry already named have their sections already: each is in
    the file once."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Schema", PROJECT, True, "Review: ledger.md\n")])
        (slice_dir / "ledger.md").write_text(
            ledger(("App", str(repo), SHA_D)))
        doc_phase_resume(slice_dir, repo, {
            "1": {**landed_in(repo, "base123", "abc123"),
                  "review_set_start": [], "review_set_ambiguous_start": []}})
        with_state(slice_dir, base_dispatches=[
            {"role": "test-fixer", "round": 1,
             "commits": reported(repo, SHA_C, SHA_A)},
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_D, SHA_A, SHA_B)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {sha: sha[:2] * 20 for sha in (SHA_A, SHA_B, SHA_C,
                                                   SHA_D)}
        # P1's range carries SHA_C: its head reaches it, its base does not
        g.merged.add(SHA_C)
        g.not_in.add((SHA_C, "base123"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        text = (slice_dir / "doc_phase" / "repo.diff").read_text()
        assert [line for line in text.splitlines()
                if line.startswith("commit ")] == [
            f"commit {SHA_A[:12]}, made by the test-fixer on a full test run's "
            f"red (r1): git diff {'96' * 6}..{SHA_A[:12]}",
            f"commit {SHA_B[:12]}, made by the test agent (acceptance r1): "
            f"git diff {'4e' * 6}..{SHA_B[:12]}"]
        diffs = [c for _, c in g.calls if c[0] == "diff"]
        assert not [c for c in diffs if any(SHA_C in a for a in c)]
        # the ledger's section and the first entry's block, a stat and a
        # diff each
        for sha in (SHA_D, SHA_A):
            read = [c for c in diffs
                    if any(a.endswith(f"..{sha}") for a in c)]
            assert [c[1].startswith("--stat") for c in read][:2] == [
                True, False]
            # the run's last look at what no review read takes the stat alone
            assert all(c[1].startswith("--stat") for c in read[2:])


def test_reported_commits_the_driver_cannot_credit_are_rows_and_no_section():
    """A merge commit, a sha the repo lacks, a root commit, a path that is
    no checkout and entries that name no repo and sha are a row each, after
    the repo's; so is a round whose verdict reported no list, and one with
    no `commits` on record — an older plugin's {before, after} record. The
    one readable commit closes the file."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "Code", PROJECT,
                                                   True)])
        gone = Path(tmp) / "gone"
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        unreadable = [{"repo": str(repo)}, {"repo": str(repo), "sha": "HEAD"},
                      "abc"]
        with_state(slice_dir, base_dispatches=[
            {"role": "test-agent", "round": 1,
             "commits": [*reported(repo, SHA_B2, SHA_B, SHA_C),
                         *reported(gone, SHA_A), *unreadable,
                         *reported(repo, SHA_A)]},
            {"role": "test-fixer", "round": 1, "commits": None},
            {"role": "test-agent", "round": 2, "before": {str(repo): "0" * 40},
             "after": {str(repo): "1" * 40}}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.toplevels = {str(repo): str(repo)}
        g.parents = {SHA_A: "96" * 20, SHA_B2: "25" * 20}   # SHA_C: a root
        g.merges.add(SHA_B2)
        g.fails.add(("rev-parse", "--verify", "--quiet", f"{SHA_B}^{{commit}}"))
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        path = slice_dir / "doc_phase" / "repo.diff"
        tail = "so its changes are not in the files above"
        lost = "any commit it made is not in the files above"
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1: {LEDGER_SUMMARY}; acceptance r1 "
                f"{SHA_A[:12]}: {LEDGER_SUMMARY})\n"
                f"- acceptance r1: {repo} {SHA_B2} — a merge commit, whose diff "
                f"would carry the branch it brought in, {tail}\n"
                f"- acceptance r1: {repo} {SHA_B} — no such commit there, {tail}\n"
                f"- acceptance r1: {repo} {SHA_C} — a root commit, with no parent "
                f"to diff against, {tail}\n"
                f"- acceptance r1: {gone} {SHA_A} — not a git checkout, {tail}\n"
                + "".join(f"- acceptance r1: {json.dumps(entry)} — unreadable: not "
                          f"a repo's path and a commit's sha, {tail}\n"
                          for entry in unreadable)
                + f"- test-fixer r1: its verdict reported no `commits` list — "
                f"{lost}\n"
                "- acceptance r2: no commits on record (the round handed back "
                "no verdict, or an earlier plugin version recorded it) — "
                f"{lost}\n- The plan is") in prompt
        text = path.read_text()
        assert text.endswith(own_commits(
            repo, (SHA_A, "the test agent (acceptance r1)", g.stat,
                   g.diff)))
        assert text.count("commit ") == 1
        assert not [c for _, c in g.calls if c[0] == "diff" and any(
            sha in a for a in c for sha in (SHA_B, SHA_B2, SHA_C))]
        log = (slice_dir / "log.txt").read_text()
        assert (f"doc phase: acceptance r1: {repo} {SHA_B2} — a merge commit, "
                "whose diff would carry the branch it brought in; its changes "
                "are not in the diff files\n") in log
        assert ("doc phase: acceptance r2 has no commits on record — any "
                "commit it made is not in the diff files\n") in log
        assert ("doc phase: test-fixer r1's verdict reported no `commits` "
                "list — any commit it made is not in the diff files\n") in log


def test_a_reported_commit_only_to_slices_gets_no_section_and_no_row():
    """In the spec repo the `slices/` tree is held out of a reported
    commit's diff too: one that touched only the run's record comes out
    empty, and a repo whose reported commits all did gets no file and no
    row."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "Code", PROJECT,
                                                   True)])
        specs = (Path(tmp) / "specs").resolve()
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        with_state(slice_dir,
                   bases={str(repo): "main", str(specs): "main"},
                   base_dispatches=[{"role": "test-agent", "round": 1,
                                     "commits": reported(specs, SHA_A)}])
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        g = r.fake_git
        g.parents = {SHA_A: "a1" * 20}
        g.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        g.stats = {f"{'a1' * 20}..{SHA_A}": ""}
        g.diff = one_line_diff("p1.py")
        assert run_to_exit(r) == 0
        assert [f.name for f in (slice_dir / "doc_phase").glob("*.diff")] == [
            "repo.diff"]
        assert ("diff", "--stat=100", f"{'a1' * 20}..{SHA_A}", "--", ".",
                ":(exclude)slices") in [c for _, c in g.calls]
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {specs}" not in prompt and "test phase r1" not in prompt
        assert (f"- {repo}: {slice_dir / 'doc_phase' / 'repo.diff'} (P1: "
                f"{LEDGER_SUMMARY})\n- The plan is") in prompt


def base_dispatch_slice(tmp):
    """A slice whose one phase lands in a sibling the test agent must push,
    the run's dispatch records read as each session sees them on disk."""
    slice_dir, repo, sib = sibling_phase_slice(tmp)
    seen = []

    def moves(head):
        def effect(loop):
            seen.append(copy.deepcopy(
                load_state(slice_dir).get("base_dispatches")))
            loop.fake_git.head = head
        return effect
    return slice_dir, repo, sib, seen, moves


def test_a_base_dispatch_is_on_disk_before_its_session_with_no_commits():
    """An acceptance round's record is written before the session with no
    `commits`, and takes the commits its verdict reported — again from its
    verdict file once the push check's nudge is over, which the nudge told the
    session to add its own commit to."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib, seen, moves = base_dispatch_slice(tmp)
        first = reported(repo, SHA_A)
        tested = reported(sib, SHA_B)
        rebased = [*tested, *reported(sib, SHA_C)]
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "-",
                                  "commits": first},
                   lambda loop: (moves("tested1")(loop),
                                 append_phase("2", "More")(loop))),
                  V["exec_done"], V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "clean", "summary": "-",
                                  "commits": tested}, moves("tested2"))]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        verdict_path = slice_dir / "test_phase_result_r2.json"
        nudges = []

        def nudge(prompt, cwd, session_id, label, role):
            nudges.append(prompt)
            verdict_path.write_text(json.dumps(
                {"outcome": "clean", "summary": "-", "commits": rebased}))
            r.fake_git.unpushed.clear()

        r._nudge = nudge
        assert run_to_exit(r) == 0
        one = {"role": "test-agent", "round": 1}
        assert seen[0] == [one]
        one["commits"] = first
        assert seen[1] == [one, {"role": "test-agent", "round": 2}]
        assert load_state(slice_dir)["base_dispatches"] == [
            one, {"role": "test-agent", "round": 2, "commits": rebased}]
        [prompt] = nudges
        assert ("Do not start other work. A commit this makes — a rebase's, a "
                "fix's — goes into `commits` in your verdict file, "
                f"{verdict_path}, as well.") in flat(prompt)


def test_a_base_dispatch_takes_a_bails_commits_and_none_at_an_interrupt():
    """A bail is the round's end: the commits its verdict reported are on
    record. An interrupt hands back no verdict, so an acceptance round the
    driver was stopped in before it heard a session keeps no `commits`, and the
    resume's round is a record of its own."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib, seen, moves = base_dispatch_slice(tmp)

        def stopped(loop):
            moves("tested1")(loop)
            raise KeyboardInterrupt

        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  (*V["test_clean"], stopped)]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 130
        assert load_state(slice_dir)["base_dispatches"] == [
            {"role": "test-agent", "round": 1}]

        blocked = ("test-agent", {"outcome": "blocked", "summary": "stuck",
                                  "commits": reported(sib, SHA_B)},
                   moves("tested2"))
        r = ScriptedLoop(slice_dir, [blocked], resume=True, repo_root=repo)
        r.fake_git.head = "tested1"
        assert run_to_exit(r) == 3
        assert load_state(slice_dir)["base_dispatches"] == [
            {"role": "test-agent", "round": 1},
            {"role": "test-agent", "round": 2,
             "commits": reported(sib, SHA_B)}]


def test_a_reattached_test_round_keeps_one_record_and_takes_its_commits():
    """The interrupted acceptance round's record was written before its
    session: the reattach finds it by role and round, and it takes the commits
    the verdict the reattached session wrote reports."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = merged_state(repo, "acceptance", test_rounds=1, base_dispatches=[
            {"role": "test-agent", "round": 1}], **green_sweep(repo))
        state["in_flight"] = {
            "phase": None, "role": "test-agent", "round": 1,
            "verdict_path": str(slice_dir / "test_phase_result_r1.json"),
            "session": "sess-crashed", "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = SpawningLoop(slice_dir,
                         [("test-agent", {"outcome": "clean", "summary": "ok",
                                          "commits": reported(repo, SHA_A)},
                           fixer_commits("tested1"))],
                         resume=True, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert ("test-agent", "sess-crashed",
                driver_config.TIMEOUTS["test-agent"]) in r.session_resumes
        assert load_state(slice_dir)["base_dispatches"] == [
            {"role": "test-agent", "round": 1,
             "commits": reported(repo, SHA_A)}]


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
