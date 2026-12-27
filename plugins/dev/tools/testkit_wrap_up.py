"""A run round its wrap-up: the session's work on disk, the repos it works in, the gate on its
commits, and a run that leaves it out. Stdlib only.
"""

import json

import close_out_edits
import close_out_entry
import close_out_routes
import close_out_worklist
import loop_errors
from tail_prompts import WRAP_UP_LANDING_CONSEQUENCE
from testkit_doc_gate import in_the_split
from testkit_git import edit, sh
from testkit_loop import ScriptedLoop, V, run_to_exit
from testkit_script import committing_in
from testkit_slice import DOCS, load_report, load_state, plant_waiting, pushes, sibling_phase_slice
from testkit_sweep import API

WRAP = "phase/074-wrap-up"
WRAP_DONE = {"outcome": "done", "summary": "fixed B1", "fixed": ["B1"],
             "words": ["P2"], "left": [], "unknown_key": "ignored"}


# The commit of `wrap_up_fixes` in the primary repo, and the one in a sibling.
W1, SW1 = "a1" * 20, "5a" * 20


def model_repos(loop, repo, *siblings):
    """FakeGit's ref model for the repos the wrap-up works in, switched on
    at the hand-back before it: each repo's base, its origin level with
    it. The full test run on record was made on those bases."""
    g = loop.fake_git
    for root, base in ((repo, "m0"), *((sib, "s0") for sib in siblings)):
        loop.state["gate_sweep"]["commits"][str(root)] = base
        for rec in loop.state.get("noted_reds") or ():
            if rec["repo"] == str(root):
                rec["head"] = base
        g.refs[str(root)] = {"main": base, "origin/main": base}
        g.dirty_roots[str(root)] = ""
        g.branch_at[str(root)] = "main"
        g.toplevels[str(root)] = str(root)


def pushes_all(loop):
    """The test agent's push, in the ref model: every origin level with its
    base."""
    for refs in loop.fake_git.refs.values():
        refs["origin/main"] = refs["main"]


def wrap_script(repo, *siblings):
    """A run round its wrap-up: the reviewer's hand-back switches the ref
    model on, the doc-writer commits `d1` on its branch, and the test agent
    pushes."""
    return [V["exec_done"],
            (*V["review_signoff"],
             lambda loop: model_repos(loop, repo, *siblings)),
            (*V["doc_done"],
             lambda loop: loop.fake_git.commit_on(repo, DOCS, "d1")),
            (*V["test_clean"], pushes_all)]


def wrap_up_fixes(repo=None, sib=None, then=None):
    """The wrap-up's session on disk: a commit on its branch in each repo
    given, B1 struck naming it — and `then`, whatever else it did."""
    def effect(loop):
        loop.store_at_dispatch = json.loads(
            (loop.slice_dir / "close-out.json").read_text())
        if repo:
            loop.fake_git.commit_on(repo, WRAP, W1)
        if sib:
            loop.fake_git.commit_on(sib, WRAP, SW1)
        close_out_edits.strike_entry(loop.slice_dir, "B1", "fixed", by="wrap-up",
                                     commit=W1)
        if then:
            then(loop)
    return effect


def reworded(slice_dir):
    """The wrap-up's: the criterion worded as the plan has it."""
    path = slice_dir / "verification.json"
    path.write_text(path.read_text().replace("says 5", "says 6"))


def wraps_up(repo, sib, *also):
    """The wrap-up's session in the world: B1 fixed in each repo and struck,
    the criterion reworded, then each of `also`."""
    def effect(loop):
        close_out_edits.strike_entry(loop.slice_dir, "B1", "fixed", by="wrap-up")
        reworded(loop.slice_dir)
        for step in also:
            step(loop)
    return (WRAP_DONE, committing_in(
        repo, "app.py", "app = 3\n", "B1: the page", committing_in(
            sib, "chart.yaml", "chart: 3\n", "B1: the chart", effect)))


def criterion(slice_dir):
    [item] = json.loads(
        (slice_dir / "verification.json").read_text())["items"]
    return item["description"]


def wrap_up_branches(repo):
    """One commit to the frontend on the base, and the wrap-up's branch cut
    from it with one to the backend; the tree is on the base."""
    edit(repo, "frontend/App.tsx", "app, a fix phase's\n")
    sh(repo, "checkout", "-q", "-b", WRAP)
    edit(repo, "backend/api.py", API.replace("x * 2", "x + x"))
    sh(repo, "checkout", "-q", "main")


def wrap_up_gated(r, wu):
    """The primary's gate on the wrap-up's commits: why it was left out, None
    where it was not."""
    try:
        with in_the_split(r):
            r._wrap_up_gate(wu, r.repo_root, WRAP, "main")
    except loop_errors.WrapUpLeftOut as e:
        return e.reason
    return None


def main_of(loop, root):
    """The commits on the base of a modelled repo, newest first."""
    g, out = loop.fake_git, []
    sha = g.refs[str(root)]["main"]
    while sha:
        out.append(sha)
        sha = g.parents.get(sha)
    return out


def left_out_event(slice_dir):
    return [e for e in json.loads((slice_dir / "close-out.json").read_text())
            ["entries"] if e["headline"].startswith(
                "The wrap-up was left out of the landing: ")]


def left_out_run(tmp, step, reason, outcome, **kw):
    """A slice with a sibling whose wrap-up is left out: `step(repo, sib)`
    is the wrap-up's script step. Checks what every soft failure leaves —
    exit 0, no wrap-up commit on any base, the store as
    the wrap-up found it, the event in the record, the outcome and its
    reason, the history row — and returns the loop and the slice."""
    slice_dir, repo, sib = sibling_phase_slice(tmp)
    plant_waiting(slice_dir)
    r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                     wrap_ups=[step(repo, sib)], **kw)
    r._nudge = lambda *a, **k: None
    assert run_to_exit(r) == 0
    g = r.fake_git
    assert main_of(r, repo) == ["d1", "m0"]
    assert main_of(r, sib) == ["s0"]
    assert pushes(r) == []
    # the branches stay, unmerged
    assert g.refs[str(sib)].get(WRAP) in (SW1, "s0")
    # the store as the wrap-up found it, each entry it was given noted that
    # it was left out (AIWF-143), the one event beside it
    store = json.loads((slice_dir / "close-out.json").read_text())
    [event] = left_out_event(slice_dir)
    [b1] = [e for e in store["entries"] if e["id"] == "B1"]
    [note] = [n for n in b1["notes"] if n.get("history") == close_out_entry.DROPPED]
    assert note["by"] == "the run loop"
    assert ("and was left out of the landing: " + reason) in note["text"][0]
    for e in store["entries"]:
        e["notes"] = [n for n in e["notes"]
                      if n.get("history") != close_out_entry.DROPPED]
    assert [e for e in store["entries"] if e["id"] != event["id"]] \
        == r.store_at_dispatch["entries"]
    assert event["headline"].startswith(
        "The wrap-up was left out of the landing: " + reason)
    assert f"`{WRAP}` at" in "\n".join(event["body"])
    # where it left commits, the event asks to land them (AIWF-176): the
    # branch per repo, and the store's commits before it and as it left it
    committed = {str(root): g.refs[str(root)][WRAP]
                 for root, base in ((repo, "m0"), (sib, "s0"))
                 if g.refs[str(root)].get(WRAP) not in (None, base)}
    if committed:
        assert event["consequence"] == WRAP_UP_LANDING_CONSEQUENCE
        assert event["proposal"].startswith(
            "fix now: land the wrap-up's branches — ")
        assert event["proposal"].endswith(" — gated once over them")
        record = event["left_out"]
        assert {row["repo"]: row["head"] for row in record["branches"]} \
            == committed
        assert [g.specs_commits[int(record[key][4:]) - 1]
                for key in ("store", "before")] == [
            "slice 074: close-out report as the wrap-up left it, before it is "
            "taken back", "slice 074: close-out report back to where it stood "
            f"before the wrap-up ({r.state['wrap_up']['store']})"]
        assert record["entries"] == ["B1"]
        assert close_out_routes.route(event)[0] == "operator:landing"
    else:
        assert event["consequence"].startswith("none in this run")
        assert "left_out" not in event and not event["proposal"]
    # never on the wrap-up's own list
    assert [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)] == ["B1"]
    report = load_report(slice_dir)
    assert f"{event['id']} — The wrap-up was left out" in report
    assert "wrap-up left out" in " ".join(report.split())
    state = load_state(slice_dir)
    assert state["wrap_up"]["outcome"] == "left_out"
    assert state["wrap_up"]["reason"].startswith(reason)
    assert [h["outcome"] for h in state["history"]
            if h["role"] == "wrap-up"] == [outcome]
    assert state["run_phase"] == "done"
    assert not (slice_dir / "bailout.json").exists()
    return r, slice_dir, repo, sib


def wording(slice_dir):
    return {item["id"]: item["description"] for item in json.loads(
        (slice_dir / "verification.json").read_text())["items"]}


def words(slice_dir, vid, text):
    """A criterion worded by hand, or a new one entered."""
    path = slice_dir / "verification.json"
    data = json.loads(path.read_text())
    item = next((i for i in data["items"] if i["id"] == vid), None)
    if item is None:
        item = {**data["items"][0], "id": vid}
        data["items"].append(item)
    item["description"] = text
    path.write_text(json.dumps(data))
