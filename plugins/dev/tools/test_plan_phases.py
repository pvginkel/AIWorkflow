"""Tests for plan_phases — plan.md's phases as the run loop parses them, a phase's own
scope, the slice-tree paths it names, and the stamp of one that landed.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_plan_phases.py` or via pytest.
"""

import contextlib
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_phases  # noqa: E402
from plan_phases import parse_plan, stamp_phase  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402

# -- plan parsing -------------------------------------------------------------

def test_parse_plan_phases_ids_and_order():
    text = (
        "# Plan\n\n## Rulings\n\ntext\n\n"
        "### P1 — First ✅ DONE 2026-07-29\n\nTarget: app\n\n"
        "### P2 — Second\n\nTarget: app\n\ndetail\n\n"
        "### P2a — Inserted\n\nTarget: ../Sibling\n\n"
        "### Pfix1 — Free-form id\n\nTarget: app\n"
    )
    phases, errors = parse_plan(text)
    assert errors == []
    assert [p.id for p in phases] == ["1", "2", "2a", "fix1"]
    assert [p.done for p in phases] == [True, False, False, False]
    assert phases[2].target == "../Sibling"


def test_parse_plan_reads_the_creates_declaration():
    """`Creates:` names a component the phase registers in the manifest —
    same style tolerance as `Target:`, absent means none. A phase that
    generates a monorepo registers several: every line counts, and so does
    every name on a line with commas (AIWF-332)."""
    text = (
        "# Plan\n\n"
        "### P1 — Stand it up\n\nTarget: app\n\nCreates: root\n"
        "Creates: backend\n\nprose between\n\nCreates: frontend\n"
        "Creates: root\n\n"
        "### P2 — Decorated\n\nTarget: app\n\n**Creates:** `othercomp`\n\n"
        "### P3 — Plain\n\nTarget: app\n\n"
        "### P4 — One line\n\nTarget: app\n\n"
        "Creates: root, `backend` , frontend,\n\n"
        "### P5 — Decorated line\n\nTarget: app\n\n"
        "**Creates**: `root`, `backend`\n"
    )
    phases, errors = parse_plan(text)
    assert errors == []
    assert [p.creates for p in phases] == [
        ["root", "backend", "frontend"], ["othercomp"], [],
        ["root", "backend", "frontend"], ["root", "backend"]]


def test_creates_on_a_done_phase_parses_and_is_inert():
    text = ("# Plan\n\n### P1 — Stood it up ✅ DONE 2026-08-30\n\n"
            "Target: app\n\nCreates: newcomp\n")
    phases, errors = parse_plan(text)
    assert errors == []
    assert phases[0].done and phases[0].creates == ["newcomp"]


def test_parse_plan_errors():
    text = (
        "### Not A Phase\n\nTarget: app\n\n"
        "### P3 — No target here\n\nbody only\n\n"
        "### P3 — Duplicate\n\nTarget: app\n"
    )
    _, errors = parse_plan(text)
    joined = "\n".join(errors)
    assert "not a phase heading" in joined
    assert "P3 has no `Target:` line" in joined
    assert "more than once" in joined


def test_parse_plan_done_needs_no_target():
    phases, errors = parse_plan("### P1 — Done phase ✅ DONE 2026-07-01\n\n"
                                "no target line\n")
    assert errors == []
    assert phases[0].done


def test_target_line_tolerates_markdown_decoration():
    phases, errors = parse_plan("### P1 — X\n\n**Target:** `app`\n")
    assert errors == []
    assert phases[0].target == "app"


def test_a_repo_ends_at_the_first_colon_after_it():
    for target, parts in (
            ("../Repo:core:backend", ("../Repo", "core:backend")),
            ("/work/Repo:core:backend", ("/work/Repo", "core:backend")),
            ("github:acme/Repo:core:backend",
             ("github:acme/Repo", "core:backend")),
            ("../Repo:app", ("../Repo", "app")),
            ("../Repo", ("../Repo", "")),
            ("github:acme/Repo", ("github:acme/Repo", "")),
            ("core:backend", ("", "core:backend")),
            ("root", ("", "root"))):
        assert plan_phases.split_repo(target) == parts, target


def test_stamp_phase_appends_once():
    with tempfile.TemporaryDirectory() as tmp:
        plan = Path(tmp) / "plan.md"
        plan.write_text("### P1 — X\n\nTarget: app\n")
        assert stamp_phase(plan, "1", "2026-07-31")
        assert "### P1 — X ✅ DONE 2026-07-31" in plan.read_text()
        # already stamped → not stamped again
        assert not stamp_phase(plan, "1", "2026-08-01")
        assert plan.read_text().count("DONE") == 1
        assert not stamp_phase(plan, "9", "2026-07-31"), "unknown id"


def test_the_review_line_is_parsed_plain_or_bold():
    phases, errors = parse_plan(
        "### P1 — Plain\n\nTarget: app\n\nReview: migration-ledger.md\n"
        "Review: second.md\n\n"
        "### P2 — Bold\n\n**Target:** `root`\n**Review:** "
        "`notes/ledger.md`\n\n"
        "### P3 — None\n\nTarget: app\n\nReviewers read the ledger.\n")
    assert not errors
    assert [p.review for p in phases] == [
        "migration-ledger.md", "notes/ledger.md", None]
    assert phases[1].target == "root"


def test_a_never_print_path_that_leads_out_of_the_targets_repo_is_refused():
    """Git takes no such path, and a diff that it refuses reads as no change:
    the whole phase was missing from the review's files and the docs' (blocking
    7 of the review of W6b). Every form that git takes is taken."""
    def refused(path, done):
        head = "### P1 — Keys" + " ✅ DONE 2026-12-24" * done
        _, errors = parse_plan(f"{head}\n\nTarget: app\nNever print: {path}\n")
        if errors:
            assert f"P1's `Never print:` names `{path}`" in errors[0]
        return bool(errors)

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repo = Path(tmp) / "App"
        repo.mkdir()
        sh(repo, "init", "-q")
        sh(repo, "commit", "-q", "--allow-empty", "-m", "init")
        for path, out in (("../specs/golden/private.md", True), ("..", True),
                          ("keys/../../specs/x.md", True), ("/etc/keys", True),
                          ("./keys/x.pem", False), ("keys/", False),
                          ("web/../keys/x.pem", False), ("*.pem", False),
                          ("..keys/x.pem", False), ("keys..pem", False)):
            assert [refused(path, done) for done in (False, True)] == [
                out, out], path
            with (contextlib.suppress(subprocess.CalledProcessError) if out
                  else contextlib.nullcontext()):
                sh(repo, "diff", "HEAD", "--", ".", f":(exclude){path}")
                assert not out, f"git takes {path}"


def test_slice_tree_paths_are_paths_under_the_spec_repos_slice_tree():
    plan = (
        "### P1 — Drop the clause from slices/074_x/slice.md\n\n"
        "Target: ../specs\n\n"
        "- `slices/DAG.md` gains the row; so does slices/DAG.md.\n"
        "- `../specs/slices/backlog/075_y/plan.md` and "
        "/work/specs/slices/archive/x.md move.\n"
        "- Read: `slices/completed/040_z/slice.md:318-319`, "
        "`otherspecs/slices/a.md`, `frontend/src/store/slices/auth.ts`.\n"
        "- Leave the `slices/` tree alone: nothing under `slices/**`.\n\n"
        "## Not in scope\n\n- `slices/after.md`\n")
    (phase,), errors = plan_phases.parse_plan(plan)
    assert not errors
    assert plan_phases.slice_tree_paths(phase, "specs") == [
        "slices/074_x/slice.md", "slices/DAG.md",
        "slices/backlog/075_y/plan.md", "slices/archive/x.md"]


def test_phase_scope_cuts_every_other_phase():
    plan = ("# Plan\n\n## Requirements / rulings\n\nR.\n\n## Phases\n\n"
            "### P1 — One\n\nTarget: app\n\none\n\n#### Its own part\n\n"
            "still one\n\n"
            "### P2 — Two\n\nTarget: app\n\ntwo\n\n"
            "## Not in scope\n\nnot this\n")
    one = plan_phases.phase_scope(plan, "1")
    assert "R." in one and "still one" in one and "not this" in one
    assert "### P2" not in one and "two" not in one
    two = plan_phases.phase_scope(plan, "2")
    assert "two" in two and "not this" in two and "one" not in two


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

