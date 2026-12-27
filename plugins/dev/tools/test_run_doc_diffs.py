"""Tests for run_doc_diffs.py: the files the doc-writer is handed, a section per phase, with the
Secret data stubbed and the never-print paths held out.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_doc_diffs.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_diffs import (  # noqa: E402
    SECRET_PATH,
    SECRET_TEXT,
    assert_no_secret_on_disk,
    secret_removal,
)
from testkit_driver import PROJECT  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_phase import specs_as_target  # noqa: E402
from testkit_slice import (  # noqa: E402
    NO_WRAP_UP,
    doc_phase_resume,
    doc_run,
    landed_in,
    make_slice,
    phase_section,
)

# -- Secret data in the diffs agents read (AIWF-51) ---------------------------
#
# Slice 050 removed five Secrets, and the doc-writer's diff file and the
# reviewer's own `git diff` carried every CA key and password into their
# transcripts. The fakes' diffs are shaped as git writes them, and the blobs
# the redactor reads at both ends of a range come from `FakeGit.blobs`.

def test_the_doc_phase_diff_stubs_secret_data_and_ignores_itself():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.stat = (f" {SECRET_PATH} | 8 --------\n"
                           " 1 file changed, 8 deletions(-)")
        r.fake_git.diff = secret_removal()
        r.fake_git.blobs = {("base123", SECRET_PATH): SECRET_TEXT}
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert (out_dir / ".gitignore").read_text() == "*\n"
        text = (out_dir / "repo.diff").read_text()
        assert text.startswith(f"{repo} — P1: git diff base123..abc123\n\n"
                               f" {SECRET_PATH} | 8 --------\n")
        lines = text.splitlines()
        assert "-[Secret ca-key: 2 data lines]" in lines
        assert "-kind: Secret" in lines and "-data:" in lines
        assert text.endswith("-data:\n-[Secret ca-key: 2 data lines]\n")
        assert ("show", f"base123:{SECRET_PATH}") in [
            c for _, c in r.fake_git.calls]
        assert_no_secret_on_disk(slice_dir)
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert ("and this file already is that. Every line inside a `kind: "
                "Secret`'s `data:` or `stringData:` is a `[Secret <name>: N "
                "data lines]` stub there: a doc needs no more of it, so never "
                "read it back from git or the files themselves.") \
            in " ".join(prompt.split())
        assert (f"doc phase: 2 Secret data line(s) stubbed in "
                f"{out_dir / 'repo.diff'}") in (slice_dir / "log.txt").read_text()


def test_a_doc_phase_diff_it_cannot_redact_bails_and_writes_none_of_it():
    flow = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: ca-key\n"
            "data: {password: aHVudGVyMg==}\n")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.stat = (f" {SECRET_PATH} | 5 -----\n"
                           " 1 file changed, 5 deletions(-)")
        r.fake_git.diff = secret_removal(flow)
        r.fake_git.blobs = {("base123", SECRET_PATH): flow}
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "redaction"
        assert bail["question"] is False and bail["phase"] is None
        assert f"{SECRET_PATH} (old side), line 5" in bail["details"]
        assert (f"in base123..abc123 of {repo}; the driver hands no agent a "
                "diff it could not redact") in bail["details"]
        assert "doc-writer" not in [s[0] for s in r.spawned]
        assert not list((slice_dir / "doc_phase").rglob("*.diff"))
        assert_no_secret_on_disk(slice_dir)


# -- a section per phase, a file per repo -------------------------------------

def test_doc_phase_diff_rows_name_unchanged_repos_without_a_file():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {repo}: no changes (P1)" in prompt
        # the folder's own .gitignore, and no diff file
        assert [f.name for f in (slice_dir / "doc_phase").iterdir()] == [
            ".gitignore"]


def test_doc_diffs_are_per_repo_and_hold_the_specs_slices_tree_out():
    """A slice landing in two repos gets a file per repo, each named after
    the phase that landed there — and in the specs repo the `slices/` tree is
    held out, so the driver's own run record and every parallel session's
    stay out of the shipped diff."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "Code")
            + "\n" + phase_section("2", "Contract", specs_as_target(tmp)))
        script = [V["exec_done"], V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x\n+y"
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert sorted(f.name for f in out_dir.glob("*.diff")) == [
            "repo.diff", "specs.diff"]
        assert (out_dir / "repo.diff").read_text().startswith(
            f"{repo} — P1: git diff base123..abc123\n")
        assert (out_dir / "specs.diff").read_text().startswith(
            f"{specs} — P2: git diff base123..abc123\n")
        specs_diffs = [c for root, c in r.fake_git.calls
                       if c[0] == "diff" and str(root) == str(specs)]
        assert specs_diffs, "the specs repo's diff was never read"
        assert all(":(exclude)slices" in c for c in specs_diffs)
        # the exclusion is scoped to the repo that holds the slice folder
        assert all("--" not in c for root, c in r.fake_git.calls
                   if c[0] == "diff" and str(root) == str(repo))
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {repo}: {out_dir / 'repo.diff'} (P1: " in prompt
        assert f"- {specs}: {out_dir / 'specs.diff'} (P2: " in prompt


def test_doc_diff_file_carries_a_section_per_phase_in_merge_order():
    """Two phases in one repo share a file — a section each, in the order
    they merged, because the ranges are not contiguous once another lane's
    merges sit between them. The row names both."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First"), ("2", "Second")])
        script = [V["exec_done"], V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x\n+y"
        assert run_to_exit(r) == 0
        out_dir = slice_dir / "doc_phase"
        assert [f.name for f in out_dir.glob("*.diff")] == ["repo.diff"]
        text = (out_dir / "repo.diff").read_text()
        assert text.index("— P1: git diff") < text.index("— P2: git diff")
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert ("(P1: 1 file changed, 1 insertion(+), 1 deletion(-); "
                "P2: 1 file changed, 1 insertion(+), 1 deletion(-))") in prompt


def test_doc_diffs_hold_a_phases_never_print_paths_out():
    """A phase's `Never print:` paths are held out of the doc phase's diff
    file as they are out of the slice review's, and the row says so: until
    0.10.147 the doc-writer alone was handed those files in full."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[(
            "1", "Keys", PROJECT, False,
            "Never print: secrets/ca.yaml, `keys/x.pem`\n")])
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-x\n+y"
        assert run_to_exit(r) == 0
        assert (slice_dir / "doc_phase" / "repo.diff").exists()
        excludes = (":(exclude)secrets/ca.yaml", ":(exclude)keys/x.pem")
        diffs = [c for root, c in r.fake_git.calls
                 if c[0] == "diff" and "base123..abc123" in c[1:3]
                 and str(root) == str(repo)]
        assert diffs, "the landed range was never diffed"
        assert all(c[-2:] == excludes for c in diffs), diffs
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert ("held out of it, because plan.md marks them never to print: "
                "`secrets/ca.yaml`, `keys/x.pem`.") in " ".join(prompt.split())


def test_a_merged_phase_without_a_landed_range_is_named_in_the_rows():
    """A phase merged under a plugin before 0.9.16, or in the crash window
    between the ff-merge and the record, has no range to diff — after a
    fast-forward the pre-merge base sha is unrecoverable. The driver says so
    in the dispatch rather than inventing a range."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True)])
        state = {
            "slice": "074_test_slice", "created_at": "t",
            "orchestrator": None, "run_phase": "docs", "tail": 2,
            "bases": {str(repo): "main"}, "known_phases": ["1"],
            "phases": {"1": {"status": "merged", "stage": None,
                             "branch": None, "target": PROJECT,
                             "executor_rounds": 1, "gate_fix_rounds": 0,
                             "review_rounds": 1, "gate_runs": 1,
                             "gate_green_commit": "abc123",
                             "gate_green_log": "x",
                             "reviewed_head": "abc123"}},
            "generation": 0, "test_rounds": 0,
            "in_flight": None, "history": [],
            "wrap_up": NO_WRAP_UP, "doc_phase": doc_run(),
        }
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert "- P1: merged with no range on record" in prompt
        assert not [c for _, c in r.fake_git.calls if c[0] == "diff"]
        assert not list((slice_dir / "doc_phase").glob("*.diff"))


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
