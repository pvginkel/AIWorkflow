"""Tests for close_out_fold — an entry folded into a later slice's slice.md, or into its
incoming_rulings.md, as the plan loop then reads it.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_fold.py` or via pytest.
"""

import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
import close_out_document  # noqa: E402
import close_out_fold  # noqa: E402
import close_out_rulings  # noqa: E402
import close_out_slices  # noqa: E402
import close_out_store  # noqa: E402
from testkit_close_out import (  # noqa: E402
    ACTION,
    DEFECT,
    SEEDED_PLAN,
    _answered,
    _bare,
    _files,
    entry_of,
    git,
    make_slice,
    plan,
    run_cli,
    with_flags,
)

# -- fold: an entry into a later slice's slice.md ------------------------------------

FOLD_SLICE = "018_dev_and_prd_stages"
PROSE = with_flags(DEFECT, kind="prose", headline="design/engine-and-sync.md names "
                   "the wrong table", body="line one\n\nline two", area=None,
                   fix="one-edit", repo="PilotAppSpecs")


def _fold_repo(tmp, git_init=True):
    """A spec repo with slice 018 reporting, an unplanned 011 in the backlog
    whose slice.md ends in blank lines, and the tree committed."""
    slice_dir = make_slice(tmp, name=FOLD_SLICE, later=("012_later_slice",))
    target = slice_dir.parent / "backlog" / "011_x" / "slice.md"
    target.parent.mkdir()
    target.write_text("# Slice 011\n\nthe ask\n\n\n")
    close_out_store.init_report(slice_dir)
    if git_init:
        git(slice_dir.parent.parent, "init", "-q")
        git(slice_dir.parent.parent, "add", ".")
        git(slice_dir.parent.parent, "commit", "-q", "--no-verify", "-m", "seed")
    return slice_dir, target


def _staged(spec):
    return subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=spec,
                          check=True, capture_output=True, text=True).stdout.split()


def _fold(slice_dir, eid, *flags):
    return run_cli("fold", slice_dir / "close-out.md", eid, *flags)


def _quoted(slice_dir, eid):
    return "\n".join(f"> {line}" if line else ">"
                     for line in close_out_document.show_view(slice_dir, [eid]).split("\n"))


def test_fold_appends_the_entry_verbatim_under_its_intro_and_stages_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, target = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        assert run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "11"}))[0] == 0
        files = _files(slice_dir)
        code, out, err = _fold(slice_dir, "P1", "--date", "2026-10-20")
        assert code == 0, err
        report_arg = slice_dir / "close-out.md"
        assert out == (
            "folded P1 into slices/backlog/011_x/slice.md (staged) — commit it, then: "
            f"close_out.py strike {report_arg} P1 --reason \"folded into slice 011\" "
            "--commit <sha> --by <you>\n")
        quoted = _quoted(slice_dir, "P1")
        assert target.read_text() == (
            "# Slice 011\n\nthe ask\n"
            "\n"
            "Slice 018's close-out, entry P1, verbatim (`close_out.py show`, 2026-10-20; "
            "report\n`slices/018_dev_and_prd_stages/close-out.md`):\n"
            "\n" + quoted + "\n")
        assert quoted.startswith("> ### P1 — design/engine-and-sync.md names the wrong "
                                 "table\n>\n> line one\n>\n> line two\n")
        assert quoted.endswith("> **Route:** the wrap-up — fold into slice 011")
        assert "> \n" not in target.read_text()
        assert _staged(spec) == ["slices/backlog/011_x/slice.md"]
        # neither the store nor the report is written: the strike is the caller's
        assert _files(slice_dir) == files
        assert entry_of(slice_dir, "P1")["strike"] is None
        # the printed strike works as printed, once the placeholders are filled
        code, _, err = run_cli("strike", report_arg, "P1", "--reason",
                               "folded into slice 011", "--commit", "abc123",
                               "--by", "wrap-up")
        assert code == 0, err


def test_fold_of_a_ruled_entry_prints_the_rule_that_records_it_once_pushed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        code, _, err = run_cli("append", slice_dir,
                               *with_flags(ACTION, headline="controller: action 1"))
        assert code == 0, err
        close_out_document.render_report(slice_dir)
        _answered(slice_dir, A1="answer: fold into 011\nby: op\n")
        assert close_out_rulings.absorb_report(slice_dir) == ["A1  answered by op: fold into 011"]
        code, out, err = _fold(slice_dir, "A1", "--into", "11")
        assert code == 0, err
        report_arg = slice_dir / "close-out.md"
        # the continuation records a ruling with `rule`, the commit pushed first
        assert out == (
            "folded A1 into slices/backlog/011_x/slice.md (staged) — commit and push it, "
            f"then: close_out.py rule {report_arg} A1 --did \"folded into slice 011\" "
            "--commit <sha>\n")
        assert entry_of(slice_dir, "A1")["strike"] is None
        # the printed rule works as printed, once the fold is committed and pushed
        git(spec, "branch", "-M", "main")
        git(spec, "remote", "add", "origin", str(_bare(tmp)))
        git(spec, "commit", "-q", "--no-verify", "-m", "fold A1")
        git(spec, "push", "-q", "-u", "origin", "main")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=spec, check=True,
                             capture_output=True, text=True).stdout.strip()
        code, _, err = run_cli("rule", report_arg, "A1", "--did", "folded into slice 011",
                               "--commit", sha)
        assert code == 0, err
        a1 = entry_of(slice_dir, "A1")
        assert a1["ruling"]["did"] == "folded into slice 011"
        assert a1["strike"]["commit"] == sha


def test_fold_into_names_the_slice_for_an_entry_without_for_or_another_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, target = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        backlog = slice_dir.parent / "backlog" / "031_in_the_backlog" / "slice.md"
        backlog.write_text("the ask\n")
        git(spec, "add", ".")
        git(spec, "commit", "-q", "--no-verify", "-m", "031")
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "11"}))        # P1
        code, out, err = _fold(slice_dir, "B1", "--into", "031_in_the_backlog")
        assert code == 0, err
        assert out.startswith("folded B1 into slices/backlog/031_in_the_backlog/slice.md "
                              "(staged)")
        assert '--reason "folded into slice 031"' in out
        text = backlog.read_text()
        assert text.startswith("the ask\n\nSlice 018's close-out, entry B1, verbatim "
                               f"(`close_out.py show`, {close_out_store._today()}; report\n")
        assert text.endswith("\n\n" + _quoted(slice_dir, "B1") + "\n")
        # --into stands in for a `for` that names another slice
        code, out, err = _fold(slice_dir, "P1", "--into", "31")
        assert code == 0, err
        assert backlog.read_text().endswith(_quoted(slice_dir, "P1") + "\n")
        assert "entry P1" not in target.read_text()
        assert _staged(spec) == ["slices/backlog/031_in_the_backlog/slice.md"]


def _fold_refused(slice_dir, eid, flags, *needles):
    spec = slice_dir.parent.parent
    before = {p: p.read_bytes() for p in spec.rglob("*") if p.is_file()
              and ".git" not in p.parts}
    code, out, err = _fold(slice_dir, eid, *flags)
    assert code == 2 and not out, (code, out, err)
    for needle in needles:
        assert needle in err, (needle, err)
    after = {p: p.read_bytes() for p in spec.rglob("*") if p.is_file()
             and ".git" not in p.parts}
    assert after == before
    return err


def test_fold_refuses_what_it_cannot_fold_and_writes_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = _fold_repo(tmp)
        root = slice_dir.parent
        for name in ("051_planned", "052_seeded"):
            (root / "backlog" / name).mkdir()
            (root / "backlog" / name / "slice.md").write_text("the ask\n")
        plan(root / "backlog" / "051_planned")
        plan(root / "backlog" / "052_seeded", how="plan")
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "11"}))       # B2
        run_cli("strike", slice_dir, "B2", "--reason", "fixed in abc")
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))       # B3
        _fold_refused(slice_dir, "B1", [], "B1 has no `for` label", "--into")
        _fold_refused(slice_dir, "B2", [], "B2 is struck", "fixed in abc")
        _fold_refused(slice_dir, "B1", ["--into", "18"], "the report's own slice")
        _fold_refused(slice_dir, "B1", ["--into", "018_dev_and_prd_stages"],
                      "the report's own slice")
        # no folder at all: not created yet, and the entry is the operator's to hold
        _fold_refused(slice_dir, "B1", ["--into", "99"], "--into 99: slice 099 is not "
                      "created yet — the entry comes to the operator, to hold for that "
                      "slice")
        _fold_refused(slice_dir, "B1", ["--into", "2"],                  # completed since
                      "--into 2: no other slice still to run has that number")
        _fold_refused(slice_dir, "B1", ["--into", "next"], "--into next names no slice")
        for planned in ("51", "052"):               # a state.json, a seeded plan.md
            _fold_refused(slice_dir, "B1", ["--into", planned],
                          "is planned or running", "never reads slice.md again",
                          "add a phase or rule on its run")
        # the entry's own for, naming a folder without a slice.md
        _fold_refused(slice_dir, "B3", [], "slices/012_later_slice/slice.md does not "
                                           "exist")
        _fold_refused(slice_dir, "B9", ["--into", "11"], "no entry B9")
        _fold_refused(slice_dir, "B1", ["--into", "11", "--date", "20-10-2026"],
                      "is not YYYY-MM-DD")


def test_fold_refuses_an_entry_the_slice_md_holds_already_wherever_the_report_moved():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, target = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "11"}))        # P1
        assert _fold(slice_dir, "P1", "--date", "2026-10-20")[0] == 0
        _fold_refused(slice_dir, "P1", [], "holds this fold already",
                      "slice 018's entry P1")
        # the slice is completed and its report moves: still the same fold
        git(spec, "commit", "-q", "--no-verify", "-m", "fold")
        moved = spec / "slices" / "completed" / FOLD_SLICE
        slice_dir.rename(moved)
        _fold_refused(moved, "P1", [], "holds this fold already")
        # the same id from another slice's report, or another id, is another fold
        assert close_out_fold._folded_already(target.read_text(), "018", "P1", FOLD_SLICE)
        assert not close_out_fold._folded_already(target.read_text(), "019", "P1", "019_other")
        assert not close_out_fold._folded_already(target.read_text(), "018", "P2", FOLD_SLICE)


def test_fold_reports_a_staging_that_fails_and_leaves_the_fold():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, target = _fold_repo(tmp, git_init=False)
        run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "011_x"}))     # P1
        code, out, err = _fold(slice_dir, "P1")
        assert code == 2 and not out, (code, out, err)
        assert "folded P1 into slices/backlog/011_x/slice.md, but staging it failed" in err
        assert "git -C" in err and "add -- slices/backlog/011_x/slice.md" in err
        assert "The fold stays in slice.md, unstaged" in err
        assert "close_out.py strike" in err
        assert target.read_text().endswith(_quoted(slice_dir, "P1") + "\n")

        def hang(argv, **kw):
            raise subprocess.TimeoutExpired(argv, kw.get("timeout"))

        target.write_text("the ask\n")
        real = close_out_fold.subprocess.run
        close_out_fold.subprocess.run = hang
        try:
            code, _, err = _fold(slice_dir, "P1")
        finally:
            close_out_fold.subprocess.run = real
        assert code == 2 and "did not answer within 30s" in err, err
        assert "entry P1" in target.read_text()


def test_fold_intro_wraps_at_100_without_breaking_a_backticked_span():
    short = close_out_fold._fold_intro("7", "B1", "2026-10-20", "x/close-out.md")
    assert short == ("Slice 7's close-out, entry B1, verbatim (`close_out.py show`, "
                     "2026-10-20; report `x/close-out.md`):")
    for n in range(40):
        intro = close_out_fold._fold_intro("0" * n + "18", "P1", "2026-10-20",
                                           "slices/completed/018_a-b_c/close-out.md")
        lines = intro.split("\n")
        assert all(len(line) <= 100 for line in lines), intro
        assert all(line.count("`") % 2 == 0 for line in lines), intro
        assert " ".join(lines) == close_out_fold.FOLD_INTRO.format(
            own="0" * n + "18", eid="P1", date="2026-10-20",
            report="slices/completed/018_a-b_c/close-out.md")


def test_fold_is_in_the_verb_block_and_writes_no_store():
    assert close_out.verb_usage("fold").splitlines()[0] == (
        "close_out.py fold <close-out.md> <id> [--into SLICE] [--date DATE]")


# -- fold: into the incoming_rulings.md of a slice its preparer seeded ---------------

SEEDED_DIR = "slices/backlog/061_seeded"


def _seeded(slice_dir):
    """Slice 061 in the backlog, its plan.md seeded by its preparer (SEEDED_PLAN),
    its slice.md read already, the two committed."""
    folder = slice_dir.parent / "backlog" / "061_seeded"
    folder.mkdir()
    (folder / "slice.md").write_text("# Slice 061\n\nthe ask\n")
    (folder / "plan.md").write_text(SEEDED_PLAN)
    spec = slice_dir.parent.parent
    git(spec, "add", ".")
    git(spec, "commit", "-q", "--no-verify", "-m", "061 seeded")
    return folder


def _bullet(slice_dir, eid, day):
    """The bullet a fold of `eid` into incoming_rulings.md writes."""
    intro = close_out_fold._fold_intro("018", eid, day, f"slices/{FOLD_SLICE}/close-out.md",
                                       bullet=True)
    return intro + "\n" + "\n".join(f"  > {line}" if line else "  >" for line in
                                    close_out_document.show_view(slice_dir, [eid]).split("\n"))


def _plan_loop():
    """plan_loop, loaded as its own suite loads it, for the reader of the file."""
    spec = importlib.util.spec_from_file_location(
        "plan_loop", Path(__file__).resolve().parent / "plan_loop.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _plan_loop_folds(folder):
    """What the plan loop does with a committed incoming_rulings.md before a
    writer pass: its text into plan.md's rulings section, the file gone."""
    pl = _plan_loop()
    incoming = folder / "incoming_rulings.md"
    body, heading, _, _ = pl.incoming_rulings(incoming.read_text())
    assert heading is None
    plan_md = folder / "plan.md"
    plan_md.write_text(pl.fold_into_rulings(plan_md.read_text(), body))
    spec = folder.parents[2]
    git(spec, "rm", "-q", "--", str(incoming))
    git(spec, "add", "--", str(plan_md))
    git(spec, "commit", "-q", "--no-verify", "-m", "fold the rulings")


def test_fold_into_a_slice_its_preparer_seeded_appends_a_bullet_to_incoming_rulings():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = _fold_repo(tmp)
        spec = slice_dir.parent.parent
        folder = _seeded(slice_dir)
        incoming = folder / "incoming_rulings.md"
        run_cli("append", slice_dir, *with_flags(PROSE, **{"for": "61"}))        # P1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "61"}))       # B1
        files = _files(slice_dir)
        code, out, err = _fold(slice_dir, "P1", "--date", "2026-10-20")
        assert code == 0, err
        report_arg = slice_dir / "close-out.md"
        assert out == (
            f"folded P1 into {SEEDED_DIR}/incoming_rulings.md (staged) — commit it, then: "
            f"close_out.py strike {report_arg} P1 --reason \"folded into slice 061\" "
            "--commit <sha> --by <you>\n")
        first = _bullet(slice_dir, "P1", "2026-10-20")
        assert incoming.read_text() == first + "\n"
        assert first.startswith(
            "- From slice 018's close-out, entry P1, verbatim (`close_out.py show`, "
            "2026-10-20; report\n  `slices/018_dev_and_prd_stages/close-out.md`):\n"
            "  > ### P1 — design/engine-and-sync.md names the wrong table\n  >\n"
            "  > line one\n  >\n  > line two\n")
        assert "> \n" not in incoming.read_text()
        # slice.md, read already, and plan.md, the loop's, are left alone
        assert (folder / "slice.md").read_text() == "# Slice 061\n\nthe ask\n"
        assert (folder / "plan.md").read_text() == SEEDED_PLAN
        assert _staged(spec) == [f"{SEEDED_DIR}/incoming_rulings.md"]
        assert _files(slice_dir) == files
        # a second entry appends a bullet, one blank line between
        assert _fold(slice_dir, "B1", "--date", "2026-10-21")[0] == 0
        assert incoming.read_text() == (first + "\n\n" + _bullet(slice_dir, "B1", "2026-10-21")
                                        + "\n")
        # the same entry again is refused, nothing written
        _fold_refused(slice_dir, "P1", [], f"{SEEDED_DIR}/incoming_rulings.md holds this "
                      "fold already — slice 018's entry P1; nothing was folded")
        # ...and still once the caller committed it and the plan loop moved its
        # text into plan.md
        git(spec, "commit", "-q", "--no-verify", "-m", "the folds")
        _plan_loop_folds(folder)
        assert not incoming.exists()
        _fold_refused(slice_dir, "P1", [], f"{SEEDED_DIR}/plan.md holds this fold "
                      "already — slice 018's entry P1")
        _fold_refused(slice_dir, "B1", [], f"{SEEDED_DIR}/plan.md holds this fold already")
        assert not incoming.exists()
        # another entry starts the file again
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "61"}))       # B2
        assert _fold(slice_dir, "B2", "--date", "2026-10-22")[0] == 0
        assert incoming.read_text() == _bullet(slice_dir, "B2", "2026-10-22") + "\n"
        # the bullet's intro, wrapped and indented, is the fold; another id, or
        # another slice's report, is another
        assert close_out_fold._folded_already(first, "018", "P1", FOLD_SLICE)
        assert not close_out_fold._folded_already(first, "018", "P2", FOLD_SLICE)
        assert not close_out_fold._folded_already(first, "019", "P1", "019_other")


def test_a_fold_into_incoming_rulings_reads_as_the_plan_loop_reads_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = _fold_repo(tmp)
        folder = _seeded(slice_dir)
        # a body with a heading and a fence of its own: quoted, neither is the file's
        run_cli("append", slice_dir, *with_flags(
            PROSE, body="line one\n\n## a heading in the body\n\n```\n### P9 — fenced\n```",
            **{"for": "61"}))                                                    # P1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "61"}))       # B1
        for eid in ("P1", "B1"):
            assert _fold(slice_dir, eid)[0] == 0
        pl = _plan_loop()
        body, heading, count, senders = pl.incoming_rulings(
            (folder / "incoming_rulings.md").read_text())
        assert (heading, count, senders) == (None, 2, ["018"])
        folded = pl.fold_into_rulings(SEEDED_PLAN, body)
        assert folded == SEEDED_PLAN.replace("\n\n## Task shape",
                                             "\n\n" + body + "\n\n## Task shape")
        assert pl.rulings_said(count, senders) == "2 rulings from slice 018"
        # the plan it leaves is still one its preparer seeded, with no phase
        (folder / "plan.md").write_text(folded)
        assert close_out_slices._stage(folder) == "planning"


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
