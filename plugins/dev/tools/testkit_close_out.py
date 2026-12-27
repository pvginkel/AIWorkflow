"""The slice folder that a test of the close-out report works on, with the slices beside it; the
command run in process; the entries the tests append, and what they read back of the store
and the report. Stdlib only.
"""

import contextlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path

import close_out
import close_out_document
import close_out_edits
import close_out_routes
import close_out_rulings
import close_out_slices
import close_out_store
import close_out_worklist
import close_out_wrap_up
import testkit_driver  # noqa: F401 — the driver's stubs


def make_slice(tmp, name="007_argocd_tools_presync_hook", later=("012_later_slice",)):
    root = Path(tmp) / "specs" / "slices"
    slice_dir = root / name
    slice_dir.mkdir(parents=True)
    for other in later:
        (root / other).mkdir()
    (root / "backlog" / "031_in_the_backlog").mkdir(parents=True)
    (root / "completed" / "002_done_long_ago").mkdir(parents=True)
    return slice_dir


def run_repo(slice_dir, name="App", siblings=("PilotApp",), spec_repo="../specs"):
    """The repo the slice's run starts from, beside the spec repo it names, with
    its siblings."""
    beside = slice_dir.parents[2]
    for repo in (name, *siblings):
        (beside / repo).mkdir(exist_ok=True)
    (beside / name / ".aiworkflowrc").write_text(f'spec_repo = "{spec_repo}"\n')
    return beside / name


def report(slice_dir):
    return (slice_dir / "close-out.md").read_text()


def store(slice_dir):
    return json.loads((slice_dir / "close-out.json").read_text())


def entry_of(slice_dir, eid):
    return next(e for e in store(slice_dir)["entries"] if e["id"] == eid)


@contextlib.contextmanager
def clock(at):
    """close_out_store's clock stopped at `at` (`_now_iso`, the time an entry is
    created)."""
    was = close_out_store._now_iso
    close_out_store._now_iso = lambda: at
    try:
        yield
    finally:
        close_out_store._now_iso = was


T1 = "2026-11-15T09:30:00.123456+01:00"
T2 = "2026-11-16T14:05:07.654321+01:00"


def run_cli(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    old_stdin = sys.stdin
    if stdin is not None:
        sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = close_out.main([str(a) for a in argv])
            except SystemExit as e:      # argparse's own usage errors
                code = e.code
    finally:
        sys.stdin = old_stdin
    return code, out.getvalue(), err.getvalue()


# A defect with every label it carries, as the CLI takes them.
DEFECT = ["--kind", "defect", "--headline", "controller: the status line is wrong",
          "--body", "the body", "--consequence", "an operator reads a wrong status",
          "--provenance", "witnessed — code-reviewer, P3 r1",
          "--trigger", "ordinary-condition", "--impact", "broken", "--signal", "silent",
          "--fix", "design", "--area", "sensitive", "--repo", "KubeCoder"]
IMPROVEMENT = ["--kind", "improvement", "--headline", "drop the duplicate helper",
               "--body", "b", "--consequence", "none", "--provenance", "read — P2 r1",
               "--benefit", "code", "--felt", "not-observable", "--change", "remove",
               "--size", "one-edit", "--product-call", "no", "--prevents", "nothing",
               "--area", "plain", "--repo", "KubeCoder",
               "--proposal", "Drop it now: one caller, one edit."]


def with_flags(base, **flags):
    """`base` with each `--flag value` replaced (None drops the flag)."""
    out = list(base)
    for name, value in flags.items():
        flag = "--" + name.replace("_", "-")
        if flag in out:
            i = out.index(flag)
            del out[i:i + 2]
        if value is not None:
            out += [flag, value]
    return out


# An action and a decision: the defect's text, the three labels, a proposal.
ACTION = with_flags(DEFECT, kind="action", fix=None, area=None, repo=None,
                    proposal="Do it before the next run: one command.")
DECISION = [*with_flags(ACTION, kind="decision", proposal=None),
            "--option", "Keep it", "nothing changes",
            "--option", "Change it", "costs a release",
            "--recommend", "Keep it"]


STATE = {
    "slice": "007_argocd_tools_presync_hook",
    "created_at": "2026-08-14T19:49:12+02:00",
    "updated_at": "2026-08-14T23:53:40+02:00",
    "run_phase": "done",
    "known_phases": ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11"],
    "appended_phases": ["9", "10", "11"],
    "bailouts": [{"reason": "protocol_failure", "phase": None, "question": False,
                  "ts": "t"},
                 {"reason": "blocked", "phase": "3", "question": False,
                  "ts": "t"}],
    "test_rounds": 1,
    "doc_phase": {"stage": "done"},
    "phases": {"1": {"landed": {"root": "/work/KubeCoder", "base": "a", "head": "b"}},
               "2": {"landed": {"root": "/work/KubeCoderSpecs", "base": "c", "head": "d"}}},
}


def fix_labels(trigger="normal-use", impact="broken", signal="silent", fix="design",
               area="plain", repo="KubeCoder", **extra):
    labels = {"trigger": trigger, "impact": impact, "signal": signal, "fix": fix,
              "area": area, "repo": repo, **extra}
    return {k: v for k, v in labels.items() if v is not None}


def imp_labels(benefit="code", felt="not-observable", change="adjust", size="one-edit",
               product_call="no", prevents="nothing", area="plain", repo="KubeCoder",
               **extra):
    return {"benefit": benefit, "felt": felt, "change": change, "size": size,
            "product-call": product_call, "prevents": prevents, "area": area,
            "repo": repo, **extra}


FOR_PLANNED = ("operator:action", "to you — an action: slice 051 is planned or running "
               "and its run never reads slice.md; add a phase or rule on its run")


def _owed(slice_dir):
    return {e["id"]: reasons for e, reasons in close_out_worklist.owed_before_push(slice_dir)}


def _owing_report(tmp):
    """B1 due before the push, B2 in a sensitive area, B3 due before the test
    and naming V03, A1 a precondition of it, B4 and I1 owed before neither."""
    slice_dir = make_slice(tmp)
    (slice_dir / "verification.json").write_text(json.dumps({"items": [{"id": "V03"}]}))
    close_out_store.init_report(slice_dir)
    plain = with_flags(DEFECT, area="plain")
    for argv in (with_flags(plain, due="push", severity="major"), DEFECT,
                 with_flags(plain, due="test", headline="V03 asks for less than D2"),
                 with_flags(ACTION, due="test", check="env STAGE_TOKEN",
                            headline="Set the stage's token"),
                 plain, with_flags(IMPROVEMENT, area="sensitive")):
        code, _, err = run_cli("append", slice_dir, *argv)
        assert code == 0, err
    return slice_dir


def _ids(owed):
    return [entry["id"] for entry, _ in owed]


def _clear(slice_dir, eid, before, text="not in what the slice committed", **kw):
    return close_out_edits.add_note(slice_dir, eid, WU, text, clears=before, **kw)


def _refused(slice_dir, argv, *needles):
    before = (slice_dir / "close-out.json").read_bytes()
    code, out, err = run_cli("append", slice_dir, *argv)
    assert code == 2 and not out, (code, out, err)
    for needle in needles:
        assert needle in err, (needle, err)
    assert (slice_dir / "close-out.json").read_bytes() == before
    return err


def plan(folder, how="state"):
    """Make a slice folder planned: a state.json, or a plan.md with a phase."""
    if how == "state":
        (folder / "state.json").write_text(json.dumps({"slice": folder.name}))
    else:
        (folder / "plan.md").write_text("# Plan\n\n## Requirements\n\n### P1 — x\n\n"
                                        "Target: app\n")


# A plan.md as the plan-preparer seeds it: the rulings section, and no phase yet.
SEEDED_PLAN = ("# Slice 061 — the seeded one\n\n## Requirements / rulings\n\n"
               "- R1–R3: slice.md's numbered requirements, verbatim, by reference\n\n"
               "## Task shape\n\nOne phase.\n")


def git(cwd, *args):
    """git with an identity and no signing, whatever the host's config says."""
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "-c", "commit.gpgsign=false", *args],
                   cwd=cwd, check=True, capture_output=True)


BY = "code-reviewer P3 r1"


# Who amends and why, which every amend says.
AMENDS = ("--amended-by", "consult 1", "--note", "it read wrong")


def _amend(slice_dir, eid, *flags, by=BY, stdin=None):
    return run_cli("amend", slice_dir, eid, *AMENDS,
                   *(("--by", by) if by is not None else ()), *flags, stdin=stdin)


def _amend_refused(slice_dir, eid, flags, *needles, by=BY):
    before = _files(slice_dir)
    code, out, err = _amend(slice_dir, eid, *flags, by=by)
    assert code == 2 and not out, (code, out, err)
    for needle in needles:
        assert needle in err, (needle, err)
    assert _files(slice_dir) == before
    return err


WU = "wrap-up"


def restated(slice_dir, eid, headline="the ask, as the wrap-up puts it",
             body="the story as it stands", date="2026-09-30"):
    """The restatement a card or a word request takes before its proposal."""
    return close_out_wrap_up.restate_entry(slice_dir, eid, WU, headline, body, date=date)
EASY = with_flags(DEFECT, fix="one-edit", area="plain")     # the wrap-up's, to fix
WORD = ("design/engine-and-sync.md, the line \"The engine syncs on demand.\" — say it syncs "
        "on start; a design record is corrected on the operator's word (CLAUDE.md § Design "
        "records)")


def _files(slice_dir):
    """The store and the two rendered files, as bytes; None for a file that is not
    there."""
    return tuple((slice_dir / name).read_bytes() if (slice_dir / name).exists() else None
                 for name in ("close-out.json", "close-out.md", "close-out-record.md"))


def places(slice_dir):
    """The ids in each place of the report that holds any, as the render puts them."""
    data = close_out_store._read_store(slice_dir)
    return {place: [e["id"] for e, _, _ in items]
            for place, items in close_out_document._placed(data, slice_dir) if items}


def route_of(slice_dir, eid):
    return close_out_routes.route(entry_of(slice_dir, eid),
                                  close_out_slices.touched_repos(slice_dir),
                                  close_out_slices.slice_stages(slice_dir))


def answer(slice_dir, eid, **lines):
    """Pilot's answer lines on one entry, read back as `absorb` reads them."""
    with close_out_store._writing(slice_dir) as data:
        return close_out_rulings._absorb(data, {eid: {"lines": lines}}, "2026-10-30")


def _every_place(tmp):
    """A slice whose report holds an entry in every place, by every way in."""
    slice_dir = make_slice(tmp, later=("012_later_slice", "051_planned"))
    plan(slice_dir.parent / "051_planned")
    (slice_dir / "state.json").write_text(json.dumps(STATE))
    (slice_dir / "plan.md").write_text(
        "# Plan\n\n### P1 — the hook ✅ DONE 2026-08-14\n\nTarget: app\n\n"
        "### P2 — the docs\n\nTarget: app\n")
    close_out_store.init_report(slice_dir)
    run_cli("append", slice_dir, *ACTION, "--check", "file .:jobs/nightly.yaml",
            "--due", "push", "--option", "Done", "--option", "Not possible",
            "say why")                                                          # A1
    run_cli("append", slice_dir, *DECISION)                                     # D1
    run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault", impact="severe",
                                             proposal="Card it: it needs a design."))  # B1
    run_cli("append", slice_dir, *with_flags(DEFECT, repo="HelmCharts"))        # B2
    run_cli("append", slice_dir, *with_flags(EASY, body="## the page\n\n```\n# k\n```"))
    restated(slice_dir, "B3", headline="edit the page, on your word",
             body="## the page, as it would be\n\n```\n# k\n```\n\nthe rule that reserves it",
             date="2026-08-14")
    close_out_wrap_up.propose_entry(slice_dir, "B3", "wrap-up", "edit the page; a rule reserves it",
                                    date="2026-08-14", mark="word")                     # B3
    run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "77"}))          # B4
    run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "51"}))          # B5
    run_cli("append", slice_dir, *DEFECT)                                       # B6
    close_out_store.append_entry(slice_dir, "defect", "unlabelled", "b", consequence="c")  # B7
    run_cli("append", slice_dir, *with_flags(DEFECT, trigger="fault"))          # B8
    close_out_store.append_entry(slice_dir, "event", "resumed", "b", consequence="none")  # E1
    run_cli("append", slice_dir, *EASY)                                         # B9
    close_out_edits.strike_entry(slice_dir, "B9", "fixed", by="wrap-up", commit="abc1234")
    close_out_edits.add_note(slice_dir, "B6", "consult 1", "still true", date="2026-08-14")
    return slice_dir


def _answered(slice_dir, **answers):
    """close-out.md with Pilot's answer lines written into the blocks named."""
    text = report(slice_dir)
    for bid, lines in answers.items():
        at = re.search(rf"^```\w+ id={bid}\n", text, re.M).end()
        end = text.index("```", at)
        text = text[:end] + lines + text[end:]
    (slice_dir / "close-out.md").write_text(text)


def _bare(tmp, name="remote.git"):
    """A bare repository under `tmp`, its branch main: the remote."""
    remote = Path(tmp) / name
    git(tmp, "init", "-q", "--bare", "-b", "main", str(remote))
    return remote
