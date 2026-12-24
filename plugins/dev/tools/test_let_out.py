"""Tests for let_out — what the slice's pushes took out, which the hold asks
nothing about again, over the slice at Delivery's door of test_delivery.py:
real git, each repo with an origin of its own, no session and no suite.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_let_out.py` or via pytest.
"""

import ast
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import close_out  # noqa: E402
import owed  # noqa: E402
import test_delivery as d  # noqa: E402
import test_run_loop as t  # noqa: E402
from loop_errors import Bailout  # noqa: E402


def enter(x, headline="A race", body="In `src/app.py`.", by="code-reviewer R1",
          kind="defect", area="sensitive", **kw):
    return close_out.append_entry(
        x.slice_dir, kind, headline, body, consequence="two writers lose one",
        provenance="read — code-reviewer", by=by, proposal="Take the lock.",
        labels={"trigger": "rare-condition", "impact": "broken",
                "signal": "silent", "fix": "design", "area": area,
                "repo": "App"}, **kw)


def changes(root, path="src/app.py", text="changed = 'by the finding'\n"):
    (root / path).write_text(text)
    t.sh(root, "add", "-A")
    t.sh(root, "commit", "-qm", f"touch {path}")


def cleared(x, *eids):
    """The wrap-up over and landed, with a clearing note on each entry."""
    for eid in eids:
        close_out.add_note(x.slice_dir, eid, "wrap-up", "Nothing of it is new.",
                           clears="push")
    x.r.state["wrap_up"] = {"outcome": "landed", "store": "s",
                            "entries": list(eids)}
    d.quiet(lambda: owed.stamp(x.r))


def asked(x):
    """The ids the next round's hold stops on, none where it goes through."""
    try:
        assert x.deliver() is False
    except Bailout as bail:
        assert bail.reason == "owed_hold", bail.details
        return [ask["id"] for ask in bail.asks]
    return []


def test_what_a_push_took_out_is_not_asked_about_before_the_next():
    """A finding's phase changes the file it names, once the first push has it
    on origin: `Fix it first` over what had gone out (review of W3's fixes,
    blocking 6)."""
    with d.door(ahead=("App",)) as x:
        changes(x.app)
        eid = enter(x)
        cleared(x, eid)
        assert asked(x) == [] and x.out(x.app)
        changes(x.app, text="changed = 'again'\n")
        assert asked(x) == [] and x.out(x.app)
            # an amendment makes it another fact
        close_out.amend_entry(x.slice_dir, eid, amended_by="code-reviewer R2",
                              note="another one", body="In `src/app.py`, twice.")
        assert asked(x) == [eid]


def test_a_file_that_origin_brought_a_change_to_asks_nothing_once_it_is_out():
    """Taken in behind the hold of the first round, by the round's own step."""
    with d.door(ahead=("App",)) as x:
        t.pushed(x.app_far, "src/app.py", "app = 'another slice'\n")
        cleared(x, enter(x))
        assert asked(x) == [] and x.out(x.app)
        t.local_commit(x.app, "src/other.py")
        assert asked(x) == [] and x.out(x.app)


def test_while_no_push_is_out_a_changed_file_asks_as_ever():
    """A stop between the hold and the push, over which the file changed."""
    with d.door(ahead=("App",)) as x:
        changes(x.app)
        eid = enter(x)
        cleared(x, eid)
        d.quiet(x.r._owed_hold)
        assert x.r.state["owed_passed"]["notes"] == {eid: 1}
        changes(x.app, text="changed = 'over the stop'\n")
        assert asked(x) == [eid]
        assert "let_out" not in x.r.state


def test_an_entry_of_the_test_phases_holds_no_push():
    """It is written on what is deployed, and reaches the operator as written.
    One of its preconditions is asked about all the same."""
    for by in ("test-agent test r1", "test-agent, test r1", "the test agent"):
        with d.door(ahead=("App",)) as x:
            assert asked(x) == []
            enter(x, by=by)
            t.local_commit(x.app, "src/other.py")
            assert asked(x) == [], by
            due = enter(x, by=by, kind="action", area="plain", due="test")
            assert asked(x) == [due], by


def test_what_a_phases_role_enters_after_a_push_holds_the_next():
    """It is about commits still to go out. So is a mark that one of them
    holds what an entry already out describes."""
    for by in ("code-writer P2 r1", "code-reviewer R2", "test-fixer r1"):
        with d.door(ahead=("App",)) as x:
            old = enter(x)
            cleared(x, old)
            assert asked(x) == []
            late = enter(x, by=by, headline="A token in the finding's phase")
            t.local_commit(x.app, "src/other.py")
            assert asked(x) == [late], by
            close_out.strike_entry(x.slice_dir, late, "fixed", by=by)
            close_out.add_note(x.slice_dir, old, by, "P2's commit holds one.",
                               unsettled="push")
            assert asked(x) == [old], by


def test_an_entry_put_back_since_the_push_was_never_let_out():
    """It stood struck when the push went out, so the hold let nothing through."""
    with d.door(ahead=("App",)) as x:
        eid = enter(x)
        close_out.strike_entry(x.slice_dir, eid, "fixed", by="code-writer P1")
        assert asked(x) == []
        close_out.unstrike_entry(x.slice_dir, eid, "code-reviewer R2",
                                 "the commit is another's")
        t.local_commit(x.app, "src/other.py")
        assert asked(x) == [eid]


def test_what_is_owed_before_the_test_phase_is_asked_after_a_push_as_before():
    with d.door(ahead=("App",)) as x:
        changes(x.app)
        eid = enter(x, area="plain", due="test")
        close_out.add_note(x.slice_dir, eid, "wrap-up", "Worded right.",
                           clears="test")
        d.quiet(lambda: owed.stamp(x.r))
        assert asked(x) == [] and x.out(x.app)
        changes(x.app, text="changed = 'again'\n")
        assert asked(x) == [eid]


def test_a_push_of_the_sessions_counts_by_what_origin_holds():
    """Where the test phase's session delivers, no row of the driver's says
    that its push went out. It may have rebased the commits first, and what
    it has not pushed is not out."""
    for how in ("as they stood", "rebased", "not at all"):
        with d.door(d.conf(app=(), deploy=(), lease=False, table=False),
                    ahead=("App",)) as x:
            changes(x.app)
            eid = enter(x)
            cleared(x, eid)
            assert asked(x) == []
            assert x.rounds[-1]["outcome"] == "agent" and not x.rows
            if how != "not at all":
                if how == "rebased":
                    t.pushed(x.app_far, "theirs.py", "x = 1\n")
                    t.sh(x.app, "pull", "-q", "--rebase", "origin", "main")
                t.sh(x.app, "push", "-q", "origin", "main")
            changes(x.app, text="changed = 'again'\n")
            assert asked(x) == ([eid] if how == "not at all" else []), how


def test_the_module_reaches_the_driver_through_the_loop_alone():
    """run_loop runs as `__main__` (loop_errors.py says why)."""
    tree = ast.parse((TOOLS / "let_out.py").read_text())
    imported = {name for n in ast.walk(tree)
                for name in ([a.name for a in n.names]
                             if isinstance(n, ast.Import) else
                             [n.module] if isinstance(n, ast.ImportFrom)
                             else [])}
    assert imported == {"pathlib", "re"}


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
