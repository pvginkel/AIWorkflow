"""The fixes pass over real git: a slice whose run is over and whose close-out is
answered, and what a session of the pass does. Stdlib only.
"""

import json
import shutil
import types
from pathlib import Path

import close_out_edits
import close_out_fixes
import close_out_rulings
import close_out_store
import close_out_wrap_up
from tail_prompts import WRAP_UP_LANDING_CONSEQUENCE
from testkit_driver import PROJECT, RunLoop
from testkit_git import commit_file, sh, tracked_repo
from testkit_loop import RealGitLoop
from testkit_slice import GITHUB, NO_WRAP_UP, doc_run, phase_section, rc

FIXES = "phase/074-fixes"
FIXES_DONE = {"outcome": "done", "summary": "fixed", "fixed": ["B1"]}
FIX_LABELS = {"trigger": "normal-use", "impact": "degraded", "signal": "silent",
              "fix": "one-edit", "area": "plain", "repo": "repo"}


def reports(made, verdict=None):
    """The verdict of a session of the pass, with the commits that its effect
    put in `made`, each (repo, sha): all that says whose they are in a repo that
    sessions share."""
    return lambda: {**(verdict or FIXES_DONE), "commits": [
        {"repo": str(root), "sha": sha} for root, sha in made]}


class FixesLoop(RealGitLoop):
    """The scripted loop over real git whose repos have origins: the pass
    fetches them and pushes to them."""

    def _fetch_origin(self, root):
        RunLoop._fetch_origin(self, root)


def fixes_world(tmp, plant=None, sibling=False, holds="", clone=False):
    """A slice whose run is over and whose close-out is answered, in
    `slices/completed/`: the code repo (and a sibling), the spec repo, each
    tracking an origin; state.json as a completed run leaves it; `plant`,
    called with the world, writes the entries and the rulings, which are
    committed and pushed after it. With `clone`, a last phase landed on
    `develop` in the scratch clone of `Target: github:acme/Widget`, which
    the run's end then removed: its origin stays, under the scratch root
    (`recloning`)."""
    root = Path(tmp).resolve()
    repo = tracked_repo(root / "repo", {
        ".aiworkflowrc": rc(), ".kubecoder/project.yaml": "projects: {}\n",
        "test-plan.md": "t\n", "doc-plan.md": "d\n", "philosophy.md": "p\n",
        "a.txt": "a\n", "b.txt": "b\n"})
    sib = (tracked_repo(root / "Sibling", {
        ".kubecoder/project.yaml": "projects: []\n", "chart.yaml": "chart\n"})
        if sibling else None)
    widget = (tracked_repo(root / "scratch" / "Widget", {
        ".kubecoder/project.yaml": "projects: []\n", "widget.yaml": "widget\n"})
        if clone else None)
    clone_pid = "3" if sib else "2"
    if widget:
        sh(widget, "checkout", "-qb", "develop")
        commit_file(widget, "widget.yaml", "widget, the slice's\n",
                    "the slice's widget phase")
        sh(widget, "push", "-q", "-u", "origin", "develop")
    specs = root / "specs"
    slice_dir = specs / "slices" / "completed" / "074_test_slice"
    slice_dir.mkdir(parents=True)
    (slice_dir / "plan.md").write_text(
        "# Slice 074 — the test slice\n\n## Phases\n\n"
        + phase_section("1", "First phase", done=True)
        + (phase_section("2", "Chart", "../Sibling", done=True) if sib else "")
        + (phase_section(clone_pid, "Widget", GITHUB, done=True)
           if widget else "")
        + holds)
    (slice_dir / "verification.json").write_text('{"items": []}\n')
    (specs / "design.md").write_text("the design record\n")
    head = sh(repo, "rev-parse", "HEAD")
    rounds = {"stage": None, "executor_rounds": 1, "review_rounds": 1,
              "gate_runs": 1}
    phases = {"1": {"status": "merged", "target": PROJECT, **rounds,
                    "landed": {"root": str(repo), "base": head, "head": head}}}
    bases = {str(repo): "main", str(specs): "main"}
    if sib:
        sib_head = sh(sib, "rev-parse", "HEAD")
        phases["2"] = {"status": "merged", "target": "../Sibling", **rounds,
                       "landed": {"root": str(sib), "base": sib_head,
                                  "head": sib_head}}
        bases[str(sib)] = "main"
    if widget:
        widget_head = sh(widget, "rev-parse", "HEAD")
        phases[clone_pid] = {
            "status": "merged", "target": GITHUB, **rounds,
            "landed": {"root": str(widget), "base": widget_head,
                       "head": widget_head}}
        bases[str(widget)] = "develop"
    (slice_dir / "state.json").write_text(json.dumps({
        "slice": "074_test_slice", "run_phase": "done", "bases": bases,
        "phases": phases, "known_phases": list(phases), "history": [],
        "shared_repos": [], "bailouts": [], "generation": 0,
        "test_rounds": 1, "exit": {"code": 0, "ts": "2026-11-15T10:00:00+00:00"},
        "progress": [{"code": "wrap-up", "label": "Wrap-up", "state": "done"}],
        "wrap_up": NO_WRAP_UP,
        "doc_phase": doc_run("done", phases=list(phases))}, indent=2))
    close_out_store.init_report(slice_dir)
    tracked_repo(specs, {})
    world = types.SimpleNamespace(slice_dir=slice_dir, repo=repo, sib=sib,
                                  specs=specs, widget=widget,
                                  scratch=root / "scratch")
    if plant is not None:
        plant(world)
        sh(specs, "add", "-A")
        sh(specs, "commit", "-qm", "the answers, read back")
        sh(specs, "push", "-q")
    if widget:
        shutil.rmtree(widget)       # the run's end: clean, all on origin
    return world


def ruled(slice_dir, eid, answer="Agree", by="pvginkel"):
    """Pilot's answer lines on `eid`, read back as `absorb` reads them."""
    with close_out_store._writing(slice_dir) as data:
        close_out_rulings._absorb(data, {eid: {"lines": {"answer": answer, "by": by}}},
                                  "2026-11-15")


def ruled_fix(slice_dir, headline, change=None, repo="repo"):
    """A defect whose proposal the operator agreed to and the continuation
    marked `fix now`."""
    eid = close_out_store.append_entry(
        slice_dir, "defect", headline, f"The body of {headline}.",
        consequence="a reader is misled", provenance="read — code-reviewer, P1 r1",
        labels={**FIX_LABELS, "repo": repo}, proposal=f"fix now: {headline}")
    ruled(slice_dir, eid)
    close_out_fixes.fix_now_entry(slice_dir, eid, "run-slice", change=change)
    return eid


def fixes_to_exit(loop):
    try:
        loop.fixes()
    except SystemExit as e:
        return e.code
    raise AssertionError("fixes() did not exit")


def fix_in(root, eid, rel="a.txt"):
    """The session's fix of `eid`: one commit on the fixes branch, its id
    in the subject."""
    def effect(loop):
        on = sh(root, "rev-parse", "--abbrev-ref", "HEAD")
        assert on.startswith(FIXES)
        path = Path(root) / rel
        commit_file(root, rel, path.read_text() + f"fixed for {eid}\n",
                    f"{eid}: the ruled change")
    return effect


def takes_back(eid):
    """The session takes the fix of `eid` back: the entry restated as a card
    request, and the card proposed."""
    def effect(loop):
        close_out_wrap_up.restate_entry(
            loop.slice_dir, eid, "wrap-up", f"{eid} needs a design",
            "Tried the ruled change; test_page went red on it.\n\nThe fix needs "
            "a choice of where the page reads its status from.")
        close_out_wrap_up.propose_entry(loop.slice_dir, eid, "wrap-up",
                                        "Card it, as this section says.", mark="card")
    return effect


def doing(*effects):
    def effect(loop):
        for one in effects:
            one(loop)
    return effect


def entry_in(slice_dir, eid):
    return next(e for e in json.loads((slice_dir / "close-out.json").read_text())
                ["entries"] if e["id"] == eid)


def left_out_world(tmp, conflict=False):
    """A slice whose first wrap-up was left out with two commits on its
    branch in the code repo: B1 and B2 fixed (struck naming them), T1
    restated as a card request — then the store taken back, its entries
    noted, the event entered asking to land the branch. Since: the operator
    ruled the event `fix now` (marked), B2 a card, T1 Agree. `conflict`:
    the doc phase's landing on main edited the line B1's commit edits."""
    def plant(w):
        repo, slice_dir = w.repo, w.slice_dir
        cut = sh(repo, "rev-parse", "main")
        sh(repo, "checkout", "-q", "-b", "phase/074-wrap-up")
        w1 = commit_file(repo, "a.txt", "a, fixed for B1\n", "B1: the page")
        w2 = commit_file(repo, "b.txt", "b, fixed for B2\n", "B2: the status")
        sh(repo, "checkout", "-q", "main")
        commit_file(repo, "a.txt" if conflict else "docs.md",
                    "a, as the docs have it\n", "docs: the doc phase")
        sh(repo, "push", "-q")
        for headline in ("the page reads wrong", "the status line is stale"):
            close_out_store.append_entry(slice_dir, "defect", headline, "b",
                                         consequence="misleads", labels=FIX_LABELS)
        close_out_store.append_entry(slice_dir, "test-gap", "no test pins the page",
                                     "the long story " * 40, consequence="drifts",
                                     labels=FIX_LABELS, proposal="card: pin it")
        sh(w.specs, "add", "-A")
        sh(w.specs, "commit", "-qm", "before the wrap-up")
        before_sha = sh(w.specs, "rev-parse", "HEAD")
        before = json.loads((slice_dir / "close-out.json").read_text())
        # the wrap-up's writes
        close_out_edits.strike_entry(slice_dir, "B1", "fixed", by="wrap-up", commit=w1)
        close_out_edits.strike_entry(slice_dir, "B2", "fixed", by="wrap-up", commit=w2)
        close_out_wrap_up.restate_entry(slice_dir, "T1", "wrap-up", "pin the page",
                                        "A test that reads the page's status.")
        close_out_wrap_up.propose_entry(slice_dir, "T1", "wrap-up", "Card it.", mark="card")
        sh(w.specs, "commit", "-qam", "as the wrap-up left it")
        left_sha = sh(w.specs, "rev-parse", "HEAD")
        left = json.loads((slice_dir / "close-out.json").read_text())
        # the leave-out: the store back, the entries noted, the event entered
        (slice_dir / "close-out.json").write_text(json.dumps(before, indent=2) + "\n")
        close_out_wrap_up.wrap_up_dropped(slice_dir, ["B1", "B2", "T1"], left,
                                          "the session timed out", "phase/074-wrap-up")
        eid = close_out_store.append_entry(
            slice_dir, "event", "The wrap-up was left out of the landing: the "
            "session timed out", "What it committed stays on its branches.",
            consequence=WRAP_UP_LANDING_CONSEQUENCE,
            proposal="fix now: land the wrap-up's branches — `phase/074-wrap-up` "
                     "in repo — gated once over them")
        close_out_fixes.set_left_out(slice_dir, eid, {
            "branches": [{"repo": str(repo), "branch": "phase/074-wrap-up",
                          "cut": cut, "head": w2}],
            "store": left_sha, "before": before_sha,
            "path": "slices/completed/074_test_slice/close-out.json",
            "entries": ["B1", "B2", "T1"]})
        ruled(slice_dir, eid)
        close_out_fixes.fix_now_entry(slice_dir, eid, "run-slice")
        ruled(slice_dir, "B2", answer="card")
        ruled(slice_dir, "T1")
        w.w1, w.w2, w.event = w1, w2, eid

    return fixes_world(tmp, plant=plant)
