"""The slice that a scripted run works on, and what a test reads of it after: its
folder and its repos, the state and the report the driver wrote, and what `kc`
prints. Stdlib only.
"""

import json
import shutil
from pathlib import Path

import close_out_document
import close_out_routes
import close_out_slices
import close_out_store
import debrief
import kc_environment
import plugin_install
import run_records
from plan_phases import stamp_phase
from testkit_driver import PROJECT, Bailout, patched
from testkit_git import sh, with_origin


def phase_section(pid, title, target=PROJECT, done=False, body=""):
    stamp = " ✅ DONE 2026-07-30" if done else ""
    return (f"### P{pid} — {title}{stamp}\n\n"
            f"Target: {target}\n\n{body}")


def rc(test=True, doc=True, push=True, devlock=False, take_origin=False):
    """What a fake target repo says about itself: the `.aiworkflowrc` the
    driver reads. The default is a project that runs everything and leases no
    dev instance; `make_slice(rc=rc(...))` builds the rest."""
    parts = ['spec_repo = "../specs"',
             'design_philosophy = "philosophy.md"', "",
             "[test_phase]",
             'strategy = "test-plan.md"' if test else "enabled = false", "",
             "[doc_phase]",
             'plan = "doc-plan.md"' if doc else "enabled = false", ""]
    if devlock or take_origin:
        parts += ["[devlock]",
                  *(['lease = "scripts/.devlock.lock"'] if devlock else []),
                  *(["take_origin = true"] if take_origin else []), ""]
    if not push:
        parts += ["[push]", "enabled = false", ""]
    return "\n".join(parts)


def make_slice(tmp, phases=None, repo=True, config=None):
    """A slice folder inside a specs-shaped tree, plus a fake target repo
    carrying the `.aiworkflowrc` the driver reads."""
    root = Path(tmp)
    slice_dir = root / "specs" / "slices" / "074_test_slice"
    slice_dir.mkdir(parents=True)
    # The spec tree's lease lives in its git dir, so the real lock runs in
    # the suite — over tmp files, with real flock.
    (root / "specs" / ".git").mkdir(exist_ok=True)
    if phases is None:
        phases = [("1", "First phase")]
    sections = [phase_section(*p) if isinstance(p, tuple) else p
                for p in phases]
    (slice_dir / "plan.md").write_text(
        "# Test slice — plan\n\n## Phases\n\n" + "\n".join(sections))
    (slice_dir / "verification.json").write_text('{"items": []}\n')
    if repo:
        repo_root = root / "repo"
        repo_root.mkdir()
        (repo_root / "test-plan.md").write_text("test procedure\n")
        (repo_root / "doc-plan.md").write_text("doc procedure\n")
        (repo_root / "philosophy.md").write_text("change discipline\n")
        (repo_root / ".aiworkflowrc").write_text(
            rc() if config is None else config)
        # The manifest makes the repo a full test run target, as the real
        # invoking repo always is.
        (repo_root / ".kubecoder").mkdir()
        (repo_root / ".kubecoder" / "project.yaml").write_text(
            "projects: {}\n")
        return slice_dir, repo_root
    return slice_dir, None


def append_phase(pid, title, target=PROJECT):
    def effect(loop):
        with open(loop.plan_path, "a") as f:
            f.write("\n" + phase_section(pid, title, target))
    return effect


def load_state(slice_dir):
    return json.loads((slice_dir / "state.json").read_text())


def doc_run(stage="writer", **extra):
    """state.json's `doc_phase` in the slice's first run of it."""
    return {"run": 1, "stage": stage, "session": None, "phases": [],
            "rounds": 0, "commits": [], "earlier": [], **extra}


# The wrap-up's record where the report held nothing for it.
NO_WRAP_UP = {"outcome": "skipped"}


def reviews_of(r):
    return [p for role, p in r.prompts if role == "code-reviewer"]


def component_argv(name):
    return ["kc", "project", "test", "--project", name]


def lint_argv(name):
    return ["kc", "project", "lint", "--project", name]


MIGRATIONS_RC = ('[migrations]\npaths = ["db/versions/*.py"]\n'
                 'check = "heads-are-one"\n')

T_SORT, T_RACE, T_OLD = ("tests/test_list.py::test_sort[a b]",
                         "e2e/chat.spec.ts › sends a message  twice",
                         "tests/test_old.py::test_clock")

KC_FULL_NAME = "test-20261101T000000Z-1.log"


def kc_said(component, mark, *lines):
    """What `kc project test` prints for one component."""
    said = "".join(f"    {line}\n" for line in lines)
    return (f"{component}: cexec modern-app uv run pytest    [{mark}]\n{said}"
            f"full output: /tmp/kc/project/{KC_FULL_NAME}\n")


def pytest_red(*names, passed=87):
    """The end of a pytest run red on `names`."""
    return (*(f"FAILED {n} - assert 0" for n in names),
            f"==== {len(names)} failed, {passed} passed in 83.74s ====")


def reviewed(*findings, outcome="issues"):
    return ("code-reviewer", {"outcome": outcome, "summary": "gaps",
                              "findings": [dict(f) for f in findings]})


def entries_in_full(slice_dir):
    """Every entry of the report, struck ones too, in full as `close_out.py
    show` prints it: the rendered report carries the ask alone, so what the
    driver wrote under an entry — body, notes, Provenance — is read from
    the store. Empty before the store holds an entry."""
    try:
        data = json.loads((slice_dir / "close-out.json").read_text())
    except FileNotFoundError:
        return ""
    ids = [e["id"] for e in data["entries"]]
    return close_out_document.show_view(slice_dir, ids) if ids else ""


def make_sibling(tmp, name="Sibling", manifest=True):
    """A sibling repo next to the fake target repo (make_slice's tmp/repo),
    so a `../Sibling` Target resolves from it."""
    sib = Path(tmp) / name
    (sib / ".git").mkdir(parents=True)
    if manifest:
        (sib / ".kubecoder").mkdir()
        (sib / ".kubecoder" / "project.yaml").write_text("projects: []\n")
    return sib


def kc_lists(**by_repo):
    """A `load_project_dirs` answering per repo, keyed by the repo's
    directory name: its component names (`[PROJECT]` for a repo not named),
    or a string for a repo whose `kc project list` fails with that message.
    `.asked` records every repo it was asked about, in order."""
    asked = []

    def load(cwd):
        cwd = Path(cwd)
        asked.append(cwd.name)
        names = by_repo.get(cwd.name, [PROJECT])
        if isinstance(names, str):
            raise Bailout("protocol_failure", details=names)
        return dict.fromkeys(names, cwd)

    load.asked = asked
    return load


def the_one_entry(slice_dir):
    """The store's one entry, with its route."""
    entries = json.loads((slice_dir / "close-out.json").read_text())["entries"]
    assert len(entries) == 1, [e["headline"] for e in entries]
    entry = entries[0]
    return entry, close_out_routes.route(entry, close_out_slices.touched_repos(slice_dir))[0]


DOC_SELECTING_RC = rc() + "\n[doc_gate]\nselection = true\n"


def flat(text):
    return " ".join(text.split())


PASSED = {"verdict": "pass", "rationale": "Shown.",
          "evidence": ["src/app.py: `ok = True`"]}


def write_criteria(slice_dir, *items):
    """verification.json with one criterion per item, each over the
    planning-time item: no verdict, rationale or evidence."""
    (slice_dir / "verification.json").write_text(json.dumps({"items": [
        {"id": f"V{i:02d}", "area": "core", "description": "It ships.",
         "verdict": None, "rationale": "", "evidence": [], **item}
        for i, item in enumerate(items, 1)]}))


def sibling_phase_slice(tmp):
    """A slice whose one phase targets a sibling repo, so `state["bases"]`
    carries two roots for the push check to walk."""
    sib = make_sibling(tmp)
    slice_dir, repo = make_slice(tmp)
    (slice_dir / "plan.md").write_text(
        "# plan\n\n" + phase_section("1", "Chart change", "../Sibling"))
    return slice_dir, repo, sib


def reported(root, *shas):
    """A verdict's `commits`: each sha, made in `root`."""
    return [{"repo": str(root), "sha": sha} for sha in shas]


DOCS = "phase/074-docs"


def plant_waiting(slice_dir):
    """An entry the table gives the wrap-up: an unlabelled defect, which it
    labels from its text."""
    close_out_store.init_report(slice_dir)
    close_out_store.append_entry(slice_dir, "Bugs", "a page reads wrong", "body",
                                 consequence="the page misleads a reader",
                                 provenance="read P1")


def tail_world(tmp, config=None):
    """A slice of two phases, one on the code repo and one on ../Sibling, its
    report holding B1 and verification.json one criterion, over real git: (the
    slice, the code repo, the sibling, the spec repo)."""
    slice_dir, repo = make_slice(tmp, config=config, phases=[
        ("1", "The app"), ("2", "The chart", "../Sibling")])
    sib, specs = make_sibling(tmp), (Path(tmp) / "specs").resolve()
    (repo / "app.py").write_text("app = 1\n")
    (sib / "chart.yaml").write_text("chart: 1\n")
    write_criteria(slice_dir, {"description": "The page says 5."})
    plant_waiting(slice_dir)
    for where in (specs, repo, sib):
        shutil.rmtree(where / ".git", ignore_errors=True)
        sh(where, "init", "-q", "-b", "main")
        sh(where, "add", "-A")
        sh(where, "commit", "-qm", "init")
    for where in (repo, sib):
        with_origin(tmp, where)
    return slice_dir, repo, sib, specs


def put_asides(slice_dir):
    """state.json's `put_aside`, and the entries they were told in."""
    rows = load_state(slice_dir).get("put_aside") or []
    return rows, [entry_of_store(slice_dir, eid) for eid in
                  dict.fromkeys(row["entry"] for row in rows)]


def entry_of_store(slice_dir, eid):
    return next((e for e in json.loads(
        (slice_dir / "close-out.json").read_text())["entries"]
        if e["id"] == eid), None)


def pushes(loop):
    """Every `git push` the driver made, as (root, branch)."""
    return [(str(root), args[2].rpartition("refs/heads/")[2])
            for root, args in loop.fake_git.calls
            if args and args[0] == "push"]


def merged_state(repo, run_phase, **extra):
    """A crashed run whose only phase has landed, stopped in `run_phase`:
    past the docs, with them and the wrap-up behind it."""
    state = {
        "slice": "074_test_slice", "created_at": "t", "orchestrator": None,
        "run_phase": run_phase, "tail": 2, "bases": {str(repo): "main"},
        "known_phases": ["1"],
        "phases": {"1": {"status": "merged", "stage": None, "branch": None,
                         "target": PROJECT, "executor_rounds": 1,
                         "gate_fix_rounds": 0, "review_rounds": 1,
                         "gate_runs": 1, "gate_green_commit": "abc123",
                         "gate_green_log": "x", "reviewed_head": "abc123"}},
        "generation": 0, "test_rounds": 0,
        "in_flight": None, "history": [],
    }
    if run_phase in ("delivery", "acceptance"):
        state.update(wrap_up=NO_WRAP_UP,
                     doc_phase=doc_run("done", phases=["1"]))
    state.update(extra)
    return state


def green_sweep(repo):
    """What the full test run left in the state of a run past it."""
    return {"sweep_runs": 1, "gate_sweep": {
        "run": 1, "commits": {str(repo): "abc123"}, "outcome": "green",
        "green": True, "results": [
            {"repo": str(repo), "component": PROJECT, "verb": "test",
             "outcome": "green", "green": True, "log": "t.log"}]}}


GITHUB = "github:acme/Widget"


def rows_of(slice_dir, role):
    return [h for h in load_state(slice_dir)["history"] if h["role"] == role]


def load_report(slice_dir):
    """What the run's render wrote: the document Pilot reads, where there is
    an ask, then the record."""
    return "".join((slice_dir / name).read_text()
                   for name in ("close-out.md", "close-out-record.md")
                   if (slice_dir / name).exists())


def creating_plan(*sections):
    return "# plan\n\n" + "\n".join(sections)


def adds_manifest(repo):
    """A script step's effect: the session wrote `repo`'s kc manifest."""
    def effect(loop):
        (Path(repo) / kc_environment.MANIFEST_REL).parent.mkdir(exist_ok=True)
        (Path(repo) / kc_environment.MANIFEST_REL).write_text("projects: []\n")
    return effect


def resume_state(target, stage="review"):
    return {
        "slice": "074_test_slice", "created_at": "t", "orchestrator": None,
        "run_phase": "phases", "bases": {}, "known_phases": ["1"],
        "phases": {"1": {"status": "in_progress", "stage": stage,
                         "branch": "phase/074-P1", "target": target,
                         "executor_rounds": 1, "gate_fix_rounds": 0,
                         "review_rounds": 0, "gate_runs": 0,
                         "gate_green_commit": None, "gate_green_log": None,
                         "reviewed_head": None}},
        "generation": 0, "test_rounds": 0,
        "in_flight": None, "history": [],
    }


def held_sibling_slice(tmp, why="a push deploys dev and prd together"):
    slice_dir, repo, sib = sibling_phase_slice(tmp)
    (slice_dir / "plan.md").write_text(
        f"# plan\n\n## Push holds\n\n- ../Sibling — {why}\n\n"
        + phase_section("1", "Chart change", "../Sibling"))
    return slice_dir, repo, sib


def ruled_plan(slice_dir, *rulings, body=None):
    """plan.md with a `## Driver rulings` section holding `rulings` — the
    one-phase plan make_slice writes, unless `body` says otherwise."""
    (slice_dir / "plan.md").write_text(
        "# plan\n\n## Driver rulings\n\n"
        + "".join(f"- {r}\n" for r in rulings) + "\n"
        + (body if body is not None else phase_section("1", "First phase")))


SETUP_ARGV = ["kc", "project", "setup"]

DEBRIEF_ASK = ("Before you hand back, add a debrief: a few lines, in your own "
               "words, on how you feel this went for you.")


GEN_BAR_OPENING = "What you append now is the first of at most"


def debrief_rows(slice_dir):
    """The run's debrief entries, as (section, round, role, words, passed,
    why)."""
    data = json.loads((slice_dir / debrief.RUN_FILE).read_text())
    return [(e["section"], e["round"], e["role"], e.get("words"),
             e.get("passed"), e.get("why")) for e in data["entries"]]


class records_in(patched):
    """The run records pointed into `tmp`: `plugin_data_dir` answers a folder
    there, as the installed plugin's would."""

    def __init__(self, tmp):
        self.data = Path(tmp) / "plugin-data"
        super().__init__(plugin_install,
                         plugin_data_dir=lambda tools_dir=None: self.data)

    def of(self, slice_dir):
        """The slice's records folder, as the loop names it."""
        return run_records.run_records_dir(slice_dir, data_dir=self.data)


def doc_phase_resume(slice_dir, repo, phases):
    """A run resumed at the doc phase's writer with every phase merged and
    stamped — `phases` maps each id to what its record carries beyond that
    (`landed`, the review-set snapshots). The wrap-up is behind it, and
    Acceptance ahead."""
    record = {"status": "merged", "stage": None, "branch": None,
              "target": PROJECT, "executor_rounds": 1, "gate_fix_rounds": 0,
              "review_rounds": 1, "gate_runs": 1,
              "gate_green_commit": "abc123", "gate_green_log": "x",
              "reviewed_head": "abc123"}
    state = {
        "slice": "074_test_slice", "created_at": "t", "orchestrator": None,
        "run_phase": "docs", "tail": 2, "bases": {str(repo): "main"},
        "known_phases": list(phases),
        "phases": {pid: {**record, **extra} for pid, extra in phases.items()},
        "generation": 0, "test_rounds": 0,
        "in_flight": None, "history": [],
        "wrap_up": NO_WRAP_UP, "doc_phase": doc_run(),
    }
    (slice_dir / "state.json").write_text(json.dumps(state))
    for pid in phases:
        stamp_phase(slice_dir / "plan.md", pid, "2026-07-30")


def landed_in(repo, base, head):
    return {"landed": {"root": str(repo), "base": base, "head": head}}


def review_diff(slice_dir, n, name="repo"):
    return (slice_dir / "review" / f"diff_r{n}" / f"{name}.diff").read_text()


def with_state(slice_dir, **extra):
    """The resumed state `doc_phase_resume` wrote, with `extra` over it."""
    state = load_state(slice_dir)
    state.update(extra)
    (slice_dir / "state.json").write_text(json.dumps(state))
